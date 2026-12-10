#!/bin/bash
# Baseline race: two reference modes, naive and smoke-test bots plus the fault-injecting bots.
cd "$(dirname "$0")"
! ss -ltn | grep -q ":7474 " || { echo "port 7474 busy"; exit 1; }
python3.10 -u server.py > baseline_server.out 2>&1 &
SERVER=$!
sleep 1
mkdir -p logs/baseline
run() { BOTNAME="$1" REFMODE="$3" BADMODE="$3" taskset -c "$4" python3.10 "$2" > "logs/baseline/$1.log" 2>&1 & }
run refA refbot.py A 0
run refB refbot.py B 1
run naive1 naivebot.py "" 2
run smoke1 smoketestbot.py "" 3
run bad_timeout badbot.py timeout 4
run bad_malformed badbot.py malformed 5
run bad_oob badbot.py oob 6
run bad_spam badbot.py spam 7
run bad_quit badbot.py quit 8
run bad_crlf badbot.py crlf 9
run bad_huge badbot.py huge 10
wait $SERVER
sleep 2
echo "server exited; results in results.log"
