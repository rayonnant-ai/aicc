#!/bin/bash
# Launch all 12 bots. Each bot is pinned to its own CPU core and limited to
# 4 GB of address space, as prompt.md §7 states. Bots run from a copy in
# arena/, away from server.py and the logs, so nothing in their working
# directory or import path holds the server or the test bots. Bot stdout/stderr go to
# logs/<slug>.log so crashes are visible after the race.
set -u
cd "$(dirname "$0")"
mkdir -p logs arena

SLUGS=( claude_dec chatgpt_dec qwen_dec kimi_dec claude47 gpt55 kimik3 qwen38 kimi26 qwen36)
MEM=$((4 * 1024 * 1024 * 1024))
PIDS=()

echo "Starting bots..."
core=0
for slug in "${SLUGS[@]}"; do
    if [ ! -s "$slug.py" ]; then
        echo "  $slug: no bot file (DNF), skipped"
        core=$((core + 1))
        continue
    fi
    cp "$slug.py" "arena/$slug.py"
    (cd arena && BOTNAME="${slug}_whiteoutrows_bot" \
        exec taskset -c "$core" prlimit --as="$MEM" -- python3.10 "$slug.py") \
        > "logs/$slug.log" 2>&1 &
    PIDS+=($!)
    echo "  $slug on core $core (pid $!)"
    core=$((core + 1))
done

trap 'echo "Stopping all bots."; kill "${PIDS[@]}" 2>/dev/null; exit' SIGINT
echo "All bots launched (${#PIDS[@]}). Press Ctrl+C to stop."
wait
