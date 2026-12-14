#!/usr/bin/env python3.10
"""
Generate AICC bot source files by asking each LLM (via OpenRouter) to write
its own implementation against the challenge's prompt.md.

Usage:
    scripts/generate_bots.py <challenge_dir> [--force] [--bots a,b,c]
                              [--parallel N] [--key PATH] [--dry-run]

For each bot listed in BOT_MODELS (or just the subset given by --bots), POSTs
the prompt.md to OpenRouter's chat completions endpoint and writes the model's
response to <challenge_dir>/<bot>.py with a leading `# bot author:` comment.

The OpenRouter key is read from ~/.openrouter/aicc_key by default.

Reasoning models (e.g. xiaomi/mimo-v2.5-pro) often spend large numbers of
tokens on internal chain-of-thought before producing any output. Every
call sets the same max_tokens (MAX_TOKENS, 128,000) so no model is stopped
early by a provider's hidden default; see the note at MAX_TOKENS.
"""
import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

# Bot slug → OpenRouter model ID. Update if a model is rebranded or new
# versions ship.
# December 2026 edition: every bot is generated here (no chat-UI bots), each
# on the latest flagship of its family as listed by OpenRouter on 2026-12-07.
BOT_MODELS = {
    'claude':   'anthropic/claude-fable-5.2',
    'chatgpt':  'openai/gpt-6.2-astra',
    'gemini':   'google/gemini-4-argon',
    'grok':     'x-ai/grok-4.7',
    'kimi':     'moonshotai/kimi-k3.1-pro',
    'deepseek': 'deepseek/deepseek-v4-pro-0813',
    'glm':      'z-ai/glm-5.4',
    'minimax':  'minimax/minimax-m4',
    'muse':     'meta/muse-wonder',
    'nemo':     'nvidia/nemotron-3-ultra-550b-a55b',
    'qwen':     'qwen/qwen4-max',
    'mimo':     'xiaomi/mimo-v2.6-pro',
}

# Display label that goes into the `# bot author:` comment at the top of
# each bot file. Tracks the friendly name from the AICC challenge tables.
BOT_LABELS = {
    'claude':   'Claude Fable 5.2',
    'chatgpt':  'ChatGPT GPT-6.2 Astra',
    'gemini':   'Gemini 4 Argon',
    'grok':     'Grok 4.7',
    'kimi':     'Kimi K3.1 Pro',
    'deepseek': 'DeepSeek V4-Pro-0813',
    'glm':      'GLM 5.4',
    'minimax':  'MiniMax M4',
    'muse':     'Meta Muse Wonder',
    'nemo':     'Nemotron 3 Ultra',
    'qwen':     'Qwen4 Max',
    'mimo':     'MiMo V2.6 Pro',
}

# Same reasoning setting for every model, sent as OpenRouter's `reasoning`
# parameter and recorded in generation.json.
REASONING = {"effort": "high"}

# Output limit, the same for every model (decided Dec 11, from Day 5 on).
# Days 1-4 sent no max_tokens; five models then stopped at exactly 65,536
# (a default applied when the field is absent) while Grok ran to 144,676.
# 128,000 is at or below the listed maximum of at least one provider for
# every model in the field (checked 2026-12-11). No provider.require_parameters:
# with it, Claude and ChatGPT got HTTP 404 on Day 5 because none of their
# reasoning endpoints accepts `temperature` (which is otherwise dropped
# silently, as on days 1-4). A provider may still stop a model earlier than
# MAX_TOKENS (Gemini stopped at 65,536 on Day 5); generation.json records
# the provider for each run.
MAX_TOKENS = 128000

SYSTEM_PROMPT = (
    "You are writing a Python 3.10 bot. Output ONLY the contents of the "
    "bot's Python source file. Do not wrap the code in markdown fences. "
    "Do not include any commentary before or after the code. The first "
    "character of your response must be the first character of the Python "
    "file."
)

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

# Bots that are NOT generated via OpenRouter (no entry in BOT_MODELS) but
# still need a `<slug>.py` shell so the user can paste the model's output
# into it. Derived from BOT_LABELS minus BOT_MODELS.
MANUAL_SLUGS = sorted(set(BOT_LABELS) - set(BOT_MODELS))

# ICoTL ("Infinite Chain-of-Thought Loop"): the model burns its entire output
# token budget on reasoning and emits no actual code (empty content,
# typically finish_reason=length). December 2026 edition rule: one ICoTL and
# the bot is DNF; there is no retry. HTTP / network failures are not ICoTL:
# they stop that bot so a human can look, and may be rerun with --bots.
MAX_ICOTL_ATTEMPTS = 1


CALL_TIMEOUT = 1800  # seconds; no answer by then = DNF (December 2026 rule)
ADMISSION_WAIT = 1800  # max total wait while OpenRouter refuses to admit a call
PROVIDER_ONLY = None   # --provider: route only to this OpenRouter provider (no fallback)


def call_openrouter(model_id, prompt_text, api_key, timeout=CALL_TIMEOUT):
    """POST a chat completion request. Returns dict with content, finish_reason,
    usage, error (None on success)."""
    body = {
        "model": model_id,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user",   "content": prompt_text},
        ],
        "temperature": 0.2,
        "reasoning": REASONING,
        "usage": {"include": True},
        "max_tokens": MAX_TOKENS,
    }
    if PROVIDER_ONLY:
        # Pin one provider, e.g. after a provider error (Dec 14, Gemini).
        # Not require_parameters: that 404s Claude and ChatGPT (Dec 11).
        body["provider"] = {"order": [PROVIDER_ONLY], "allow_fallbacks": False}
    req = urllib.request.Request(
        OPENROUTER_URL,
        data=json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type":  "application/json",
            "HTTP-Referer":  "https://aicc.rayonnant.ai",
            "X-Title":       "AICC bot generation",
        },
    )
    # A 402 "in_flight_budget_exhausted" or a 429 means OpenRouter refused
    # the request before any model saw it (the key's limit was reserved by
    # other calls in flight). That is not the model's one chance: wait and
    # resend, for up to ADMISSION_WAIT seconds, and say so on stderr.
    waited = 0.0
    while True:
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.load(resp)
            break
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors='replace')[:400]
            refused = e.code == 429 or (e.code == 402 and 'in_flight' in body)
            if refused and waited < ADMISSION_WAIT:
                try:
                    pause = min(120.0, max(5.0, float(e.headers.get('Retry-After') or 30)))
                except ValueError:
                    pause = 30.0
                print(f"[wait] {model_id}: HTTP {e.code} before the model ran; "
                      f"retrying in {pause:.0f}s (waited {waited:.0f}s so far)",
                      file=sys.stderr, flush=True)
                time.sleep(pause)
                waited += pause
                continue
            return {"error": f"HTTP {e.code}: {body}",
                    "content": "", "finish_reason": None, "usage": {}}
        except Exception as e:
            return {"error": f"{type(e).__name__}: {e}",
                    "content": "", "finish_reason": None, "usage": {}}

    if 'choices' not in data:
        return {"error": f"No choices in response: {json.dumps(data)[:300]}",
                "content": "", "finish_reason": None, "usage": data.get('usage', {})}
    choice = data['choices'][0]
    if choice.get('finish_reason') == 'error' and not (choice.get('message') or {}).get('content'):
        # The provider returned an error in place of an answer (Dec 14: Google,
        # 0 tokens in, 4.6 s). Like an HTTP error, it is not an ICoTL.
        detail = json.dumps(choice.get('error') or data.get('error') or {})[:300]
        return {"admission_wait": waited,
                "error": f"provider error (finish_reason=error): {detail}",
                "content": "", "finish_reason": "error", "usage": data.get('usage', {}),
                "provider": data.get('provider')}
    return {
        "admission_wait": waited,
        "error":         None,
        "content":       choice['message'].get('content') or '',
        "finish_reason": choice.get('finish_reason'),
        "usage":         data.get('usage', {}),
        "provider":      data.get('provider'),
    }


def write_bot_file(path, label, model_id, content):
    header = f"# bot author: {label} ({model_id} via OpenRouter)\n"
    with open(path, 'w', encoding='utf-8') as f:
        f.write(header)
        f.write(content)
        if not content.endswith('\n'):
            f.write('\n')


def create_shell(path, label, force):
    """Write a one-line shell file for a manually-generated bot. Returns
    'created', 'skipped' (file already has content) or 'error: <msg>'."""
    if os.path.exists(path) and os.path.getsize(path) > 0 and not force:
        return "skipped"
    try:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(f"# bot author: {label}\n")
        return "created"
    except OSError as e:
        return f"error: {e}"


def to_snake_case(camel):
    """ConvertCamelCase → convert_camel_case."""
    return re.sub(r'(?<!^)(?=[A-Z])', '_', camel).lower()


def create_start_race(challenge_dir, force):
    """Write start_race.sh with every bot in BOT_LABELS, BOTNAME=<slug>_<challenge>_bot.
    Returns ('created'|'skipped'|'error: ...', path)."""
    path = os.path.join(challenge_dir, 'start_race.sh')
    if os.path.exists(path) and os.path.getsize(path) > 0 and not force:
        return "skipped", path
    challenge_snake = to_snake_case(
        os.path.basename(os.path.normpath(challenge_dir)))
    slugs = list(BOT_LABELS)
    botnames = [f"{s}_{challenge_snake}_bot" for s in slugs]
    py_files = [f"{s}.py" for s in slugs]
    bw = max(len(b) for b in botnames)
    pw = max(len(p) for p in py_files)
    lines = [
        '#!/bin/bash',
        '',
        'echo "Starting bots..."',
        '',
    ]
    for i, (slug, botname, py) in enumerate(zip(slugs, botnames, py_files), 1):
        lines.append(
            f"BOTNAME={botname:<{bw}} python3.10 {py:<{pw}} & PID{i}=$!"
        )
    pids = ' '.join(f"$PID{i}" for i in range(1, len(slugs) + 1))
    lines.extend([
        '',
        f"trap \"echo 'Stopping all bots.'; "
        f"kill {pids} 2>/dev/null; exit\" SIGINT",
        '',
        f'echo "All bots launched ({len(slugs)} of them). '
        f'Press Ctrl+C to stop."',
        '',
        'wait',
        '',
    ])
    try:
        with open(path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))
        os.chmod(path, 0o755)
        return "created", path
    except OSError as e:
        return f"error: {e}", path


def py_compile(path):
    """Return (ok, error_message)."""
    r = subprocess.run(
        ['python3.10', '-m', 'py_compile', path],
        capture_output=True, text=True,
    )
    return (r.returncode == 0, r.stderr.strip())


def generate_one(slug, model_id, label, prompt_text, target_path, api_key,
                 dry_run, force):
    """Generate one bot file. Returns dict suitable for the summary table.

    ICoTL (empty content) is tried MAX_ICOTL_ATTEMPTS times in total.
    HTTP / network errors are not retried — they terminate immediately.
    """
    result = {
        "slug":  slug,
        "model": model_id,
        "skipped": False,
        "ok":    False,
        "lines": 0,
        "chars": 0,
        "compile_ok": None,
        "compile_err": None,
        "finish": None,
        "tokens_in":  None,
        "tokens_out": None,
        "tokens_reasoning": None,
        "cost":  None,
        "elapsed": None,
        "attempts": 0,
        "provider": None,
        "error": None,
    }

    if dry_run:
        result["skipped"] = True
        result["error"] = "dry-run"
        return result

    if os.path.exists(target_path) and os.path.getsize(target_path) > 0 and not force:
        result["skipped"] = True
        result["error"] = "file exists; use --force to overwrite"
        return result

    elapsed = 0.0
    cost_total = 0.0
    icotl_reasons = []
    for attempt in range(1, MAX_ICOTL_ATTEMPTS + 1):
        result["attempts"] = attempt
        t0 = time.monotonic()
        api = call_openrouter(model_id, prompt_text, api_key)
        # Time spent waiting for OpenRouter to admit the call isn't the model's.
        elapsed += time.monotonic() - t0 - api.get("admission_wait", 0.0)
        result["elapsed"] = elapsed
        cost_total += api.get("usage", {}).get("cost") or 0
        result["cost"] = cost_total if cost_total else None
        result["provider"] = api.get("provider")

        if api["error"]:
            if api["error"].startswith(("TimeoutError", "timeout")):
                # No answer within the call timeout (30 min). December 2026
                # rule: that is a DNF, same as an ICoTL, with no rerun.
                result["error"] = f"no answer within {CALL_TIMEOUT // 60} min — DNF"
                result["finish"] = "call_timeout"
                return result
            # HTTP / network failure — do not retry. Different failure mode
            # than ICoTL; needs human investigation, may be rerun.
            result["error"] = api["error"]
            return result

        content = api["content"]
        reasoning = api['usage'].get(
            'completion_tokens_details', {}).get('reasoning_tokens')
        if not content.strip():
            result.update({
                "tokens_in":  api["usage"].get('prompt_tokens'),
                "tokens_out": api["usage"].get('completion_tokens'),
                "tokens_reasoning": reasoning,
            })
            icotl_reasons.append(
                f"#{attempt}: finish={api['finish_reason']} "
                f"reasoning={reasoning}")
            # ICoTL — try again unless we're out of attempts.
            continue

        # Got content — strip fence, write, compile-check, done.
        content = strip_markdown_fences(content)
        write_bot_file(target_path, label, model_id, content)
        ok, err = py_compile(target_path)
        result.update({
            "ok":            True,
            "lines":         content.count('\n') + (0 if content.endswith('\n') else 1),
            "chars":         len(content),
            "compile_ok":    ok,
            "compile_err":   err,
            "finish":        api["finish_reason"],
            "tokens_in":     api["usage"].get('prompt_tokens'),
            "tokens_out":    api["usage"].get('completion_tokens'),
            "tokens_reasoning": reasoning,
        })
        return result

    # Exhausted all attempts on ICoTL.
    result["error"] = (f"ICoTL × {MAX_ICOTL_ATTEMPTS} attempt(s) — "
                       f"DNF.  " + "; ".join(icotl_reasons))
    result["finish"] = "icotl"
    return result


def strip_markdown_fences(s):
    """Remove ```python ... ``` wrapping if the model included it."""
    s = s.strip()
    if s.startswith('```'):
        first_nl = s.find('\n')
        if first_nl != -1:
            s = s[first_nl + 1:]
        if s.endswith('```'):
            s = s[:-3]
        elif s.rfind('```') != -1:
            s = s[:s.rfind('```')]
    return s.rstrip() + '\n'


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('challenge_dir',
                   help='Path to the challenge directory containing prompt.md')
    p.add_argument('--bots',
                   help='Comma-separated bot slugs to generate (default: all)')
    p.add_argument('--force', action='store_true',
                   help='Overwrite bot files that already exist with content')
    p.add_argument('--parallel', type=int, default=4,
                   help='Concurrent OpenRouter requests (default: 4)')
    p.add_argument('--key', default='~/.openrouter/aicc_key',
                   help='Path to the OpenRouter API key file')
    p.add_argument('--dry-run', action='store_true',
                   help='Print plan and exit without calling the API')
    p.add_argument('--provider',
                   help='Route only to this OpenRouter provider name, no fallback')
    args = p.parse_args()
    global PROVIDER_ONLY
    PROVIDER_ONLY = args.provider

    challenge_dir = os.path.abspath(args.challenge_dir)
    prompt_path = os.path.join(challenge_dir, 'prompt.md')
    if not os.path.isfile(prompt_path):
        sys.exit(f"prompt.md not found at {prompt_path}")
    prompt_text = open(prompt_path, encoding='utf-8').read()

    key_path = os.path.expanduser(args.key)
    if not os.path.isfile(key_path):
        sys.exit(f"OpenRouter key not found at {key_path}")
    api_key = open(key_path).read().strip()

    if args.bots:
        requested = [s.strip() for s in args.bots.split(',') if s.strip()]
        unknown = [s for s in requested if s not in BOT_LABELS]
        if unknown:
            sys.exit(f"Unknown bot slugs: {unknown}. "
                     f"Known: {list(BOT_LABELS)}")
        api_slugs = [s for s in requested if s in BOT_MODELS]
        manual_slugs = [s for s in requested if s in MANUAL_SLUGS]
    else:
        api_slugs = list(BOT_MODELS)
        manual_slugs = list(MANUAL_SLUGS)

    print(f"[*] Challenge: {challenge_dir}")
    print(f"[*] Prompt:    {prompt_path} ({len(prompt_text)} chars)")
    print(f"[*] API bots:    {len(api_slugs)}  (parallel={args.parallel})")
    print(f"[*] Manual shells: {len(manual_slugs)}")
    if args.dry_run:
        for s in api_slugs:
            print(f"    {s:10s} → {BOT_MODELS[s]}")
        for s in manual_slugs:
            print(f"    {s:10s} → shell ({BOT_LABELS[s]})")
        print(f"    start_race.sh → BOTNAME=<slug>_"
              f"{to_snake_case(os.path.basename(os.path.normpath(challenge_dir)))}_bot")
        return

    print()

    # start_race.sh — always evaluate, write if missing or --force.
    status, sr_path = create_start_race(challenge_dir, args.force)
    marker = ("RACE CREATED" if status == "created" else
              "RACE SKIP" if status == "skipped" else
              "RACE FAIL")
    print(f"[{marker:14s}] start_race.sh  path={sr_path}")
    if status.startswith("error"):
        print(f"             ↳ {status}")

    print()

    # Manual shells first — synchronous, fast.
    for slug in manual_slugs:
        target = os.path.join(challenge_dir, f"{slug}.py")
        status = create_shell(target, BOT_LABELS[slug], args.force)
        marker = ("SHELL CREATED" if status == "created" else
                  "SHELL SKIP" if status == "skipped" else
                  "SHELL FAIL")
        print(f"[{marker:14s}] {slug:10s} {BOT_LABELS[slug]:42s}  "
              f"path={target}")
        if status.startswith("error"):
            print(f"             ↳ {status}")

    if api_slugs:
        print()

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.parallel) as ex:
        future_map = {}
        for slug in api_slugs:
            target = os.path.join(challenge_dir, f"{slug}.py")
            f = ex.submit(generate_one,
                          slug, BOT_MODELS[slug], BOT_LABELS[slug],
                          prompt_text, target, api_key,
                          args.dry_run, args.force)
            future_map[f] = slug
        for f in concurrent.futures.as_completed(future_map):
            slug = future_map[f]
            r = f.result()
            results.append(r)
            status = ("OK" if r["ok"] and r["compile_ok"] else
                      "OK (no-compile)" if r["ok"] else
                      "SKIP" if r["skipped"] else
                      "FAIL")
            elapsed = f"{r['elapsed']:.1f}s" if r['elapsed'] else "-"
            cost = f"${r['cost']:.4f}" if r['cost'] is not None else "-"
            attempts = r.get("attempts", 0)
            attempts_str = f" attempts={attempts}" if attempts > 1 else ""
            print(f"[{status:14s}] {slug:10s} {r['model']:42s}  "
                  f"lines={r['lines']:4d}  finish={r['finish']}  "
                  f"in={r['tokens_in']} out={r['tokens_out']} "
                  f"reasoning={r['tokens_reasoning']}  "
                  f"cost={cost}  t={elapsed}{attempts_str}")
            if r["error"]:
                print(f"             ↳ {r['error']}")
            if r["ok"] and not r["compile_ok"]:
                print(f"             ↳ syntax error: {r['compile_err']}")

    # Summary
    print()
    n_ok = sum(1 for r in results if r["ok"] and r["compile_ok"])
    n_compile_fail = sum(1 for r in results if r["ok"] and not r["compile_ok"])
    n_fail = sum(1 for r in results if not r["ok"] and not r["skipped"])
    n_skip = sum(1 for r in results if r["skipped"])
    total_cost = sum((r["cost"] or 0) for r in results)
    print(f"[=] {n_ok} compiled OK   {n_compile_fail} compile errors   "
          f"{n_fail} API failures   {n_skip} skipped")
    print(f"[=] Total cost: ${total_cost:.4f}")

    # Persist what was generated, with which model and settings, and what it
    # cost, so the article can report it and the next estimate is measured.
    record_path = os.path.join(challenge_dir, 'generation.json')
    record = {}
    if os.path.exists(record_path):
        with open(record_path, encoding='utf-8') as f:
            record = json.load(f)
    stamp = time.strftime('%Y-%m-%dT%H:%M:%S%z')
    for r in results:
        if r["skipped"]:
            continue
        # Keep every run (e.g. a rerun after an HTTP error) so the reported
        # cost of a bot is everything spent on it for this challenge.
        entry = record.setdefault(r["slug"], {"runs": []})
        entry["runs"].append({
            "model": r["model"], "label": BOT_LABELS[r["slug"]],
            "reasoning": REASONING, "max_tokens": MAX_TOKENS,
            "provider": r["provider"], "generated_at": stamp,
            "ok": r["ok"], "compile_ok": r["compile_ok"],
            "finish": r["finish"], "attempts": r["attempts"],
            "tokens_in": r["tokens_in"], "tokens_out": r["tokens_out"],
            "tokens_reasoning": r["tokens_reasoning"], "cost": r["cost"],
            "elapsed_s": r["elapsed"], "error": r["error"],
        })
        entry["total_cost_usd"] = round(
            sum(run["cost"] or 0 for run in entry["runs"]), 6)
        # False if OpenRouter didn't report a cost for some run that may
        # have been billed: the article must say "unknown", not $0.
        entry["cost_complete"] = all(
            run["cost"] is not None or run["tokens_out"] is None
            for run in entry["runs"])
        if not entry["cost_complete"]:
            print(f"[!] {r['slug']}: OpenRouter returned no cost for a "
                  f"billed run; total_cost_usd is incomplete")
    with open(record_path, 'w', encoding='utf-8') as f:
        json.dump(record, f, indent=2, sort_keys=True)
        f.write('\n')
    print(f"[=] Generation record: {record_path}")


if __name__ == '__main__':
    main()
