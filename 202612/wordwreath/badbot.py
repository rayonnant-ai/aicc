# Fault-injection bot for the baseline race. BADMODE picks the fault:
#   timeout  - sleeps past the 20 s budget, then sends END late
#   illegal  - submits a word that is not in the list
#   spam     - floods more than 26^k lines
#   quit     - disconnects in round 3
#   crlf     - terminates lines with \r\n
#   joint    - repeats the wreath twice (caught as duplicate_word)
import os
import socket
import sys
import time

from smoketestbot import first_cycle


def main():
    name = os.environ.get('BOTNAME')
    mode = os.environ.get('BADMODE', '')
    if not name:
        sys.exit("BOTNAME not set")
    sock = socket.create_connection(('localhost', 7474))
    f = sock.makefile('r', encoding='ascii', newline='\n')
    sock.sendall((name + '\n').encode())
    while True:
        line = f.readline()
        if not line or line == 'TOURNAMENT_END\n':
            return
        parts = line.split()
        if parts[0] != 'ROUND':
            continue
        rnd, k, n = int(parts[1]), int(parts[2]), int(parts[3])
        words = [f.readline()[:-1] for _ in range(n)]
        wreath = first_cycle(words, k)
        nl = '\n'
        if mode == 'timeout':
            time.sleep(22)
        elif mode == 'illegal':
            wreath = ['zzzzqqq'] + wreath
        elif mode == 'spam':
            wreath = ['a' * 10] * (26 ** k + 50)
        elif mode == 'quit' and rnd == 3:
            sock.close()
            return
        elif mode == 'crlf':
            nl = '\r\n'
        elif mode == 'joint':
            wreath = wreath + wreath      # duplicate_word fires before the joint check
        sock.sendall((''.join(w + nl for w in wreath) + 'END' + nl).encode())
        print(f.readline().strip(), flush=True)
        f.readline()


if __name__ == '__main__':
    main()
