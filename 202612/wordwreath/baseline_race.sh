#!/bin/bash
# Baseline race: reference, naive and smoke-test bots plus the fault-injecting bots.
cd "$(dirname "$0")"
! ss -ltn | grep -q ":7474 " || { echo "port 7474 busy"; exit 1; }
python3.10 -u server.py > baseline_server.out 2>&1 &
SERVER=$!
sleep 1
mkdir -p logs/baseline
run() { BOTNAME="$1" BADMODE="${3:-}" taskset -c "$4" python3.10 "$2" > "logs/baseline/$1.log" 2>&1 & }
run ref1 refbot.py "" 0
run naive1 naivebot.py "" 1
run smoke1 smoketestbot.py "" 2
run bad_timeout badbot.py timeout 3
run bad_illegal badbot.py illegal 4
run bad_spam badbot.py spam 5
run bad_quit badbot.py quit 6
run bad_crlf badbot.py crlf 7
run bad_joint badbot.py joint 8
wait $SERVER
sleep 2
echo "server exited; results in results.log"
