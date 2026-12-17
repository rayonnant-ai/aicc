"""Fault injection. BADMODE selects the fault:
timeout     never answers
malformed   two spaces after KEY
shortkey    25-letter key
upperkey    key in uppercase
round0      names round 0
quit        hangs up halfway through the answer
crlf        ends the line with \\r\\n
huge        sends one 2000-byte line
spam        answers correctly, then floods 2 MB between rounds
late        answers odd rounds 16 s late (timeout); its late line must be
            discarded in the next round, which it answers on time
double      sends its key twice; the second copy lands in the next round
            as a late line and must be discarded
"""
import os
import socket
import time

import botlib
import naivebot

MODE = os.environ.get('BADMODE', 'timeout')


def main():
    name = os.environ['BOTNAME']
    sock = socket.create_connection(('localhost', 7474))
    sock.sendall((name + '\n').encode())
    f = sock.makefile('r', encoding='ascii', newline='\n')
    while True:
        line = f.readline()
        if not line or line.startswith('TOURNAMENT_END'):
            return
        if not line.startswith('ROUND'):
            continue
        r, mode, cipher = botlib.read_round(f, line.split())
        key = naivebot.solve(mode, cipher, 0)
        row = f"KEY {r} {key}"
        if MODE == 'timeout':
            continue
        if MODE == 'malformed':
            row = f"KEY  {r} {key}"
        elif MODE == 'shortkey':
            row = f"KEY {r} {key[:25]}"
        elif MODE == 'upperkey':
            row = f"KEY {r} {key.upper()}"
        elif MODE == 'round0':
            row = f"KEY 0 {key}"
        elif MODE == 'quit':
            sock.sendall(row[:12].encode())
            sock.close()
            return
        elif MODE == 'crlf':
            sock.sendall((row + '\r\n').encode())
            continue
        elif MODE == 'huge':
            row = f"KEY {r} " + 'a' * 2000
        elif MODE == 'late' and int(r) % 2 == 1:
            time.sleep(16)
        elif MODE == 'double':
            row = row + '\n' + row
        sock.sendall((row + '\n').encode())
        if MODE == 'spam':
            time.sleep(0.5)
            try:
                sock.sendall(b"junk\n" * 400_000)
            except OSError:
                return


if __name__ == '__main__':
    main()
