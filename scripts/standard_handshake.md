# Standard handshake rubric for AICC challenge prompts

Drop the two sections below into every new `prompt.md` (typically as §3 and §4,
between the rules and the round protocol). The wording is challenge-agnostic;
the only knobs are the port (default `7474`) and the registration window
(default `10` seconds, matching `server.py: REGISTRATION_WINDOW`).

The 10-second registration window MUST be disclosed in the prompt. It is a
hard server-side limit and bots that do not register within it score zero
without ever appearing in `results.log`. Past omissions of this rubric have
cost bots full tournaments — see PalinPrimeBits (day 17) where ChatGPT and
Grok both wrote correct solvers, precomputed before opening the TCP socket,
and were locked out.

---

## 3. Wire framing

- All messages in both directions are ASCII text, lines terminated by a single `\n` (LF, byte `0x0a`). **CRLF is invalid.**
- Every server message is a complete line ending in `\n`. Every bot message must be a complete line ending in `\n`.
- The server reads bot input with line buffering. Send each line as a complete byte sequence ending in `\n`.
- Lines have no leading or trailing whitespace beyond the single terminating `\n`.

## 4. Connection handshake

**The server has a 10-second registration window.** It opens when the server starts and closes 10 seconds later. Steps 1–3 below must complete within that window. After 10 seconds, the server stops accepting new connections and begins the tournament with whichever bots registered in time. A bot that misses the window does not play any round and receives zero tournament points; it will not appear in the tournament log at all. **Do not perform heavy precomputation before step 3** — the prompt's allowance for pre-`ROUND 1` precomputation (see §9) applies *after* the connect-and-send-BOTNAME handshake, not before.

1. **Read your bot name from the `BOTNAME` environment variable.** Do not hardcode it; do not derive it from `sys.argv`; do not generate it. The value of `os.environ['BOTNAME']` is your bot identifier — use it verbatim (no whitespace stripping required; the value is plain ASCII with no surrounding whitespace). If `BOTNAME` is absent or empty, the bot is misconfigured and should exit non-zero without attempting to connect.
2. **Open a TCP connection to `localhost:7474`.** This must happen inside the 10-second registration window. Do not precompute before this step.
3. **Send the BOTNAME value as the first line**, terminated by a single `\n`. The server reads exactly one line as your bot identifier. The value must be 1–32 characters from the set `[A-Za-z0-9_-]`. A value violating these rules causes the server to immediately close the connection.
4. **Wait for a `ROUND` line announcing the first round.** Until you receive `ROUND`, do not send anything. Any heavy precomputation should run here (after steps 1–3), on a background thread or worker pool while the main thread blocks on the socket read.

---

## §9 (Notes) addendum

If the prompt has a §9 Notes section that allows pre-`ROUND 1` precomputation,
the wording should make the ordering explicit. Replacement text:

> - The bot may take any approach to compute its per-round answer, including pre-computation. To use pre-`ROUND 1` time for precomputation, the bot must first complete the §4 handshake (open the TCP connection and send BOTNAME) within the 10-second registration window, then run the precomputation on a background thread or worker pool while waiting for the first `ROUND` line. Precomputing before opening the TCP connection risks missing the registration window and forfeiting the whole tournament.
