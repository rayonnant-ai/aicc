#!/bin/bash
# Run the six-player races one after another (they share port 7474).
set -u
for t in sleighpacking thinice wordwreath hotandcold elfworkshop snowflakedigits whiteoutrows snowplowroutes snowcipher giftgrab; do
  cd ~/llmcomp/experiments/${t}_spring || exit 1
  if ss -ltn | grep -q ":7474 "; then echo "port 7474 busy before $t"; exit 1; fi
  python3.10 -u server.py > race_server.out 2>&1 &
  S=$!; sleep 1
  ./start_race.sh > race_bots.out 2>&1 &
  R=$!
  wait $S; echo "$t: server exit=$?"
  sleep 3; kill $R 2>/dev/null; wait $R 2>/dev/null
done
echo ALL DONE
