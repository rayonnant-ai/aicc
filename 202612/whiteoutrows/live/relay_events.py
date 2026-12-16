#!/usr/bin/env python3
"""Copy the race's spectator feed to the stream machine (runs on the race box).

The server appends events to whiteoutrows/events/<start>.jsonl on local
disk. This copies new complete lines from the newest such file into DEST
(default ~/shared/aicc-live, the laptop's SMB share), under the same name,
four times a second. If the share stalls or fails only this process waits;
the race never does. Errors are printed with a timestamp and retried.

    python3 live/relay_events.py [--dest DIR]
"""
import argparse
import glob
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.join(HERE, '..', 'events')


def log(msg):
    print(time.strftime('%H:%M:%S'), msg, file=sys.stderr, flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dest', default=os.path.expanduser('~/shared/aicc-live'))
    args = ap.parse_args()
    current, offset, failing = None, 0, False
    log(f"relaying {os.path.abspath(SRC_DIR)} -> {args.dest}")
    while True:
        files = sorted(glob.glob(os.path.join(SRC_DIR, '*.jsonl')))
        if files and files[-1] != current:
            current, offset = files[-1], 0
            log(f"new race feed: {os.path.basename(current)}")
        if current:
            try:
                with open(current, 'rb') as f:
                    f.seek(offset)
                    chunk = f.read()
                end = chunk.rfind(b'\n') + 1          # complete lines only
                if end:
                    os.makedirs(args.dest, exist_ok=True)
                    with open(os.path.join(args.dest, os.path.basename(current)), 'ab') as out:
                        out.write(chunk[:end])
                    offset += end
                if failing:
                    log("share writable again")
                    failing = False
            except OSError as e:
                if not failing:
                    log(f"ERROR writing to {args.dest}: {e} (retrying every 2 s)")
                failing = True
                time.sleep(2)
                continue
        time.sleep(0.25)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
