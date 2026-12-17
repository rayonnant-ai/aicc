#!/bin/bash
# Baseline race: reference bots (corpus and dictionary-only quadgrams), the
# naive and smoke-test bots, and the fault-injecting bots. The fault bots do
# little work, so they share core 11 with the smoke bot.
cd "$(dirname "$0")"
! ss -ltn | grep -q ":7474 " || { echo "port 7474 busy"; exit 1; }
python3.10 -u server.py > baseline2_server.out 2>&1 &
SERVER=$!
sleep 1
mkdir -p logs/baseline
run() { BOTNAME="$1" BADMODE="$3" REFSTATS="$5" taskset -c "$4" python3.10 "$2" > "logs/baseline/$1.log" 2>&1 & }
run ref_corpus refbot.py "" 8 corpus
run ref_dict refbot.py "" 9 dict
run naive1 naivebot.py "" 10
run smoke1 smoketestbot.py "" 11
for m in timeout malformed shortkey upperkey round0 quit crlf huge spam late double; do
    run "bad_$m" badbot.py "$m" 11
done
wait $SERVER
sleep 2
echo "server exited; results in results.log"
