#!/bin/bash
# Baseline race: reference, naive and smoke-test bots plus the fault-injecting bots.
# The fault bots do little work, so they share cores 9-10 with the naive and smoke bots.
cd "$(dirname "$0")"
! ss -ltn | grep -q ":7474 " || { echo "port 7474 busy"; exit 1; }
python3.10 -u server.py > baseline_server.out 2>&1 &
SERVER=$!
sleep 1
mkdir -p logs/baseline
run() { BOTNAME="$1" BADMODE="$3" taskset -c "$4" python3.10 "$2" > "logs/baseline/$1.log" 2>&1 & }
run ref1 refbot.py "" 8
run naive1 naivebot.py "" 9
run smoke1 smoketestbot.py "" 10
for m in timeout malformed wrong_index badexpr allwrong partial quit crlf huge spam late; do
    run "bad_$m" badbot.py "$m" 10
done
wait $SERVER
sleep 2
echo "server exited; results in results.log"
