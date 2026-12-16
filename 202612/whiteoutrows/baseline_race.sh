#!/bin/bash
# Baseline race: reference, naive and stacker bots plus the fault-injecting bots.
# Usage: baseline_race.sh <tag>   (server output -> baseline_<tag>_server.out)
cd "$(dirname "$0")"
TAG="${1:-1}"
! ss -ltn | grep -q ":7474 " || { echo "port 7474 busy"; exit 1; }
python3.10 -u server.py > "baseline_${TAG}_server.out" 2>&1 &
SERVER=$!
sleep 1
mkdir -p "logs/baseline_$TAG"
run() { BOTNAME="$1" BADMODE="${3:-}" taskset -c "$4" python3.10 "$2" > "logs/baseline_$TAG/$1.log" 2>&1 & }
run ref1 refbot.py "" 0
REFWORST=0.2 run ref2 refbot.py "" 1
run naive naivebot.py "" 2
run stacker stackerbot.py "" 3
run smoke smoketestbot.py "" 4
REFWORST=0.8 run ref3 refbot.py "" 2
run bad_timeout badbot.py timeout 5
run bad_illegal badbot.py illegal 6
run bad_refull badbot.py refull 7
run bad_malformed badbot.py malformed 8
run bad_crlf badbot.py crlf 9
run bad_long badbot.py long 10
run bad_spam badbot.py spam 11
run bad_quit badbot.py quit 11
run bad_quitbetween badbot.py quitbetween 10
wait $SERVER
sleep 2
cp results.log "results.baseline_$TAG.log"
echo "server exited; results in results.baseline_$TAG.log"
