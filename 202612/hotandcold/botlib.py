"""Shared client loop for the HotAndCold test bots (refbot, naivebot, smoketestbot).
Generated contest bots are single files and don't use this."""
import os
import socket
import sys


class RoundInvalid(Exception):
    pass


class Conn:
    def __init__(self):
        name = os.environ.get('BOTNAME')
        if not name:
            sys.exit("BOTNAME not set")
        self.sock = socket.create_connection(('localhost', 7474))
        self.f = self.sock.makefile('r', encoding='ascii', newline='\n')
        self.send(name)
        self.probes = 0

    def send(self, line):
        self.sock.sendall((line + '\n').encode('ascii'))

    def readline(self):
        line = self.f.readline()
        if not line:
            raise EOFError
        return line.rstrip('\n')

    def probe(self, x, y):
        """Return distance, 0 for a found gift. Raises RoundInvalid."""
        self.send(f"PROBE {x} {y}")
        self.probes += 1
        r = self.readline()
        if r.startswith('DIST '):
            return int(r[5:])
        if r.startswith('FOUND '):
            return 0
        if r.startswith('INVALID'):
            raise RoundInvalid(r)
        raise RuntimeError(f"unexpected reply {r!r}")


def run(solve_field):
    """solve_field(conn, W, H, K) must find all K gifts of the current field."""
    c = Conn()
    while True:
        try:
            line = c.readline()
        except EOFError:
            return
        if line == 'TOURNAMENT_END':
            return
        if line.startswith('ROUND '):
            _, r, W, H, K, F = line.split()
            W, H, K = int(W), int(H), int(K)
            try:
                while True:
                    line = c.readline()
                    if line.startswith('FIELD '):
                        solve_field(c, W, H, K)
                    elif line.startswith('OK') or line.startswith('INVALID'):
                        print(f"round {r}: {line}", flush=True)
                        break
                    else:
                        raise RuntimeError(f"unexpected line {line!r}")
            except RoundInvalid as e:
                print(f"round {r}: {e}", flush=True)
        # END_ROUND and anything else: ignore
