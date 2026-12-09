# bot author: Nemotron 3 Ultra (nvidia/nemotron-3-ultra-550b-a55b via OpenRouter)
# bot author: GPT-4o
import os
import sys
import socket
import time
import random

def find_wreath(words, k, time_limit=19.0):
    """Return a list of words forming a valid wreath."""
    start_time = time.monotonic()

    # Map each k-mer to a compact integer ID
    kmer_to_id = {}
    id_to_kmer = []
    def get_kmer_id(kmer):
        if kmer not in kmer_to_id:
            kmer_to_id[kmer] = len(id_to_kmer)
            id_to_kmer.append(kmer)
        return kmer_to_id[kmer]

    # Preprocess words: (word_str, prefix_id, suffix_id, length)
    word_data = []
    for w in words:
        pref = w[:k]
        suff = w[-k:]
        pid = get_kmer_id(pref)
        sid = get_kmer_id(suff)
        word_data.append((w, pid, sid, len(w)))

    n_words = len(word_data)
    n_kmers = len(id_to_kmer)

    # Build adjacency: prefix_id -> list of (word_index, suffix_id, length)
    adj = [[] for _ in range(n_kmers)]
    for idx, (w, pid, sid, length) in enumerate(word_data):
        adj[pid].append((idx, sid, length))

    # Sort adjacency by word length descending (longest first)
    for lst in adj:
        lst.sort(key=lambda x: x[2], reverse=True)

    best_cycle = None
    best_length = 0

    # Check for self-loops (1-word wreaths)
    for idx, (w, pid, sid, length) in enumerate(word_data):
        if pid == sid and length > best_length:
            best_length = length
            best_cycle = [idx]

    # Beam search parameters
    BEAM_WIDTH = 200
    MAX_EDGES_PER_NODE = 20

    # Initialize beam with top words by length
    sorted_indices = sorted(range(n_words), key=lambda i: word_data[i][3], reverse=True)
    initial_paths = []
    for idx in sorted_indices[:BEAM_WIDTH]:
        w, pid, sid, length = word_data[idx]
        if pid == sid:
            continue
        visited = (1 << pid) | (1 << sid)
        used = (1 << idx)
        initial_paths.append((length, sid, pid, visited, used, [idx]))

    beam = initial_paths

    # Beam search loop
    while beam and (time.monotonic() - start_time) < time_limit:
        new_paths = []
        for total_len, current, start, visited, used, path in beam:
            edges = adj[current]
            for word_idx, next_kmer, length in edges[:MAX_EDGES_PER_NODE]:
                if (used >> word_idx) & 1:
                    continue
                if next_kmer == start:
                    # Can close the cycle
                    new_len = total_len + length
                    if new_len > best_length:
                        best_length = new_len
                        best_cycle = path + [word_idx]
                else:
                    if (visited >> next_kmer) & 1:
                        continue
                    new_visited = visited | (1 << next_kmer)
                    new_used = used | (1 << word_idx)
                    new_len = total_len + length
                    new_path = path + [word_idx]
                    new_paths.append((new_len, next_kmer, start, new_visited, new_used, new_path))

        if not new_paths:
            break
        new_paths.sort(key=lambda x: x[0], reverse=True)
        beam = new_paths[:BEAM_WIDTH]

    # If we found a cycle, return it
    if best_cycle is not None:
        return [word_data[i][0] for i in best_cycle]

    # Fallback: search for a 2-cycle
    for idx1, (w1, p1, s1, len1) in enumerate(word_data):
        if p1 == s1:
            continue
        for word_idx2, s2, len2 in adj[s1]:
            if word_idx2 == idx1:
                continue
            if s2 == p1:
                return [w1, word_data[word_idx2][0]]

    # Fallback: random walks
    random.seed(42)
    for _ in range(5000):
        if (time.monotonic() - start_time) > time_limit:
            break
        idx = random.randrange(n_words)
        w, pid, sid, length = word_data[idx]
        if pid == sid:
            best_cycle = [idx]
            break
        visited = (1 << pid) | (1 << sid)
        used = (1 << idx)
        path = [idx]
        current = sid
        start = pid
        for _ in range(200):
            edges = adj[current]
            valid = [(wi, nk, l) for wi, nk, l in edges
                     if not ((used >> wi) & 1) and (nk == start or not ((visited >> nk) & 1))]
            if not valid:
                break
            closing = [(wi, nk, l) for wi, nk, l in valid if nk == start]
            if closing:
                wi, nk, l = max(closing, key=lambda x: x[2])
                best_cycle = path + [wi]
                break
            else:
                wi, nk, l = max(valid, key=lambda x: x[2])
                path.append(wi)
                used |= (1 << wi)
                visited |= (1 << nk)
                current = nk
        if best_cycle:
            break

    if best_cycle is None:
        # Should not happen (problem guarantees at least one wreath), but return first word to avoid crash
        return [words[0]]

    return [word_data[i][0] for i in best_cycle]


def main():
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(('localhost', 7474))
    sock.sendall((botname + '\n').encode('ascii'))

    # Use a file-like object for line reading
    rfile = sock.makefile('r', encoding='ascii')

    while True:
        line = rfile.readline()
        if not line:
            break
        line = line.rstrip('\n')
        if line == 'TOURNAMENT_END':
            break
        if not line.startswith('ROUND'):
            continue

        # Parse ROUND header
        parts = line.split()
        round_num = int(parts[1])
        k = int(parts[2])
        n = int(parts[3])

        words = []
        for _ in range(n):
            w = rfile.readline()
            if not w:
                break
            words.append(w.rstrip('\n'))

        # Compute wreath
        wreath = find_wreath(words, k)

        # Send submission
        out = sock.makefile('w', encoding='ascii')
        for w in wreath:
            out.write(w + '\n')
        out.write('END\n')
        out.flush()

        # Read result lines
        result = rfile.readline().rstrip('\n')
        end_round = rfile.readline().rstrip('\n')
        # We ignore the result for now; just continue

    sock.close()


if __name__ == '__main__':
    main()
