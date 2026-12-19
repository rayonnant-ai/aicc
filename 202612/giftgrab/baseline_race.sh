#!/bin/bash
# Baseline race: reference, greedy and naive bots plus fault bots.
# Usage: baseline_race.sh <tag> [fast]   (fast: GG_FAST=1 GG_CONCURRENT=1)
cd "$(dirname "$0")"
TAG="${1:-1}"
! ss -ltn | grep -q ":7474 " || { echo "port 7474 busy"; exit 1; }
if [ "${2:-}" = fast ]; then export GG_FAST=1 GG_CONCURRENT=1; fi
python3.10 -u server.py > "baseline_${TAG}_server.out" 2>&1 &
SERVER=$!
sleep 1
mkdir -p "logs/baseline_$TAG"
run() { BOTNAME="$1" BADMODE="${3:-}" taskset -c "$4" python3.10 "$2" > "logs/baseline_$TAG/$1.log" 2>&1 & }
run ref1 refbot.py "" 0
REFLOOK=0 run ref2 refbot.py "" 1
REFCONTEST=0 REFLOOK=0 run greedy refbot.py "" 2
run naive naivebot.py "" 3
run bad_slow badbot.py slow 4
run bad_sometimesslow badbot.py sometimesslow 5
run bad_malformed badbot.py malformed 6
run bad_quit badbot.py quit 7
run bad_silent badbot.py silent 8
run bad_crlf badbot.py crlf 9
run bad_wrongturn badbot.py wrongturn 10
run bad_spam badbot.py spam 11
wait $SERVER
sleep 2
cp results.log "results.baseline_$TAG.log"
echo "server exited; results in results.baseline_$TAG.log"
