#!/usr/bin/env python3
"""WhiteoutRows live viewer (runs on the stream laptop; Python 3.8+, stdlib only).

Serves the live page and the race's event feed to OBS on this machine only:

    python live_view.py --feed "C:\\path\\to\\shared\\aicc-live"

then point an OBS Browser source at http://127.0.0.1:8765/ (1920 x 1080).

--feed is the folder the race box's relay writes into (the laptop's own copy
of the shared folder). The newest *.jsonl file in it is the current race.
The server binds 127.0.0.1, so nothing on the network can reach it.
"""
import argparse
import glob
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
FEED = None


def log(msg):
    print(time.strftime('%H:%M:%S'), msg, file=sys.stderr, flush=True)


def newest_feed():
    files = sorted(glob.glob(os.path.join(FEED, '*.jsonl')))
    return files[-1] if files else None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):   # quiet: one line per request is noise
        pass

    def do_GET(self):
        if self.path in ('/', '/index.html'):
            with open(os.path.join(HERE, 'live.html'), 'rb') as f:
                body = f.read()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)
        elif self.path == '/events':
            self.stream()
        else:
            self.send_error(404)

    def send_event(self, data, kind=None):
        msg = (f"event: {kind}\n" if kind else '') + f"data: {data}\n\n"
        self.wfile.write(msg.encode('utf-8'))
        self.wfile.flush()

    def stream(self):
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        current, offset, buf, bad = None, 0, b'', 0
        last_beat = time.monotonic()
        try:
            while True:
                path = newest_feed()
                if path and path != current:
                    current, offset, buf = path, 0, b''
                    log(f"streaming {os.path.basename(path)}")
                    self.send_event(json.dumps({'file': os.path.basename(path)}), 'reset')
                if current:
                    try:
                        with open(current, 'rb') as f:
                            f.seek(offset)
                            chunk = f.read()
                    except OSError as e:
                        log(f"ERROR reading {current}: {e}")
                        chunk = b''
                    offset += len(chunk)
                    buf += chunk
                    *lines, buf = buf.split(b'\n')
                    for raw in lines:
                        try:
                            obj = json.loads(raw)
                        except ValueError:
                            bad += 1
                            log(f"skipped a malformed feed line ({bad} so far)")
                            continue
                        self.send_event(json.dumps(obj, separators=(',', ':')))
                if time.monotonic() - last_beat > 10:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
                    last_beat = time.monotonic()
                time.sleep(0.2)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            log("page disconnected")


def main():
    global FEED
    ap = argparse.ArgumentParser()
    ap.add_argument('--feed', required=True, help="folder the relay writes *.jsonl into")
    ap.add_argument('--port', type=int, default=8765)
    args = ap.parse_args()
    FEED = os.path.abspath(args.feed)
    if not os.path.isdir(FEED):
        sys.exit(f"feed folder not found: {FEED}")
    srv = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    srv.daemon_threads = True
    log(f"watching {FEED}")
    log(f"open http://127.0.0.1:{args.port}/ (OBS Browser source, 1920 x 1080)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
