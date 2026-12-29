# bot author: Qwen3.6 Plus (qwen/qwen3.6-plus via OpenRouter)
# bot author: Claude 3.5 Sonnet
import os
import sys
import socket
import time
import random

def load_dictionary(path):
    with open(path) as f:
        return set(line.strip() for line in f if line.strip())

COMMON_TRIGRAMS = {
    "the", "and", "ing", "ion", "for", "has", "nce", "tis", "oft", "men",
    "ent", "hat", "his", "sta", "con", "com", "oun", "ter", "whi", "res",
    "ver", "pro", "ith", "all", "cor", "are", "rea", "der", "ere", "est",
    "eve", "get", "her", "how", "ill", "inc", "int", "ive", "les", "man",
    "not", "one", "ont", "ora", "ore", "ors", "ose", "ost", "our", "out",
    "ove", "own", "per", "ric", "rit", "ros", "row", "rst", "sco", "sed",
    "ses", "sha", "she", "shi", "sho", "sic", "sin", "sio", "sit", "sle",
    "sma", "sme", "sna", "sne", "sno", "son", "sor", "sou", "spe", "spi",
    "spo", "sta", "ste", "sti", "sto", "str", "stu", "sub", "suc", "sun",
    "sup", "sur", "swe", "swi", "sym", "sys", "tab", "tac", "tal", "tan",
    "tar", "tas", "ted", "tel", "tem", "ten", "ter", "tes", "tha", "the",
    "thi", "tho", "thr", "thu", "tic", "tie", "til", "tim", "tin", "tio",
    "tis", "tit", "tle", "ton", "tor", "tos", "tou", "tra", "tre", "tri",
    "tro", "tru", "two", "ual", "ube", "uce", "uch", "uck", "ude", "udi",
    "udo", "udy", "ued", "uel", "uen", "uer", "ues", "uet", "uff", "uge",
    "ugh", "ugi", "ugo", "ugs", "uha", "uhe", "uhi", "uho", "uid", "uil",
    "uin", "uis", "uit", "uke", "ula", "ule", "uli", "ull", "ulo", "uls",
    "ult", "ulu", "ume", "umi", "ump", "ums", "umu", "una", "und", "une",
    "ung", "uni", "unk", "uno", "uns", "unt", "unu", "upa", "upe", "upi",
    "upo", "ups", "ura", "urb", "urd", "ure", "urf", "urg", "uri", "url",
    "urm", "urn", "uro", "urr", "urs", "urt", "uru", "ury", "usa", "use",
    "ush", "usk", "uss", "ust", "usu", "uta", "ute", "uth", "uti", "uto",
    "uts", "uty", "uum", "uva", "uve", "uxa", "uxe", "uxi", "uxo", "uxu",
    "uya", "uye", "uyi", "uyo", "uyu", "vab", "vac", "vad", "vae", "vag",
    "vah", "vai", "val", "vam", "van", "var", "vas", "vat", "vau", "vaw",
    "vay", "vea", "vec", "ved", "vee", "veg", "vei", "vel", "vem", "ven",
    "ver", "ves", "vet", "veu", "vew", "vey", "via", "vic", "vid", "vie",
    "vig", "vil", "vin", "vio", "vir", "vis", "vit", "viv", "viz", "vla",
    "vle", "vli", "vlo", "vlu", "vma", "vme", "vmi", "vmo", "vmu", "vna",
    "vne", "vni", "vno", "vnu", "voa", "voc", "vod", "voe", "vog", "voi",
    "vol", "vom", "von", "voo", "vor", "vos", "vot", "vou", "vow", "vox",
    "voy", "vra", "vre", "vri", "vro", "vru", "vsa", "vse", "vsi", "vso",
    "vsu", "vta", "vte", "vti", "vto", "vtu", "vua", "vue", "vui", "vuo",
    "vuu", "vwa", "vwe", "vwi", "vwo", "vwu", "vxa", "vxe", "vxi", "vxo",
    "vxu", "vya", "vye", "vyi", "vyo", "vyu", "vza", "vze", "vzi", "vzo",
    "vzu", "wab", "wac", "wad", "wae", "wag", "wah", "wai", "wal", "wam",
    "wan", "war", "was", "wat", "wau", "waw", "way", "wea", "web", "wed",
    "wee", "weg", "wei", "wel", "wem", "wen", "wer", "wes", "wet", "weu",
    "wew", "wey", "wha", "whe", "whi", "who", "why", "wia", "wic", "wid",
    "wie", "wig", "wil", "win", "wir", "wis", "wit", "wiz", "wla", "wle",
    "wli", "wlo", "wlu", "wma", "wme", "wmi", "wmo", "wmu", "wna", "wne",
    "wni", "wno", "wnu", "woa", "woc", "wod", "woe", "wog", "woi", "wol",
    "wom", "won", "woo", "wor", "wos", "wot", "wou", "wow", "wox", "woy",
    "wra", "wre", "wri", "wro", "wru", "wsa", "wse", "wsi", "wso", "wsu",
    "wta", "wte", "wti", "wto", "wtu", "wua", "wue", "wui", "wuo", "wuu",
    "wwa", "wwe", "wwi", "wwo", "wwu", "wxa", "wxe", "wxi", "wxo", "wxu",
    "wya", "wye", "wyi", "wyo", "wyu", "wza", "wze", "wzi", "wzo", "wzu",
    "xab", "xac", "xad", "xae", "xag", "xah", "xai", "xal", "xam", "xan",
    "xar", "xas", "xat", "xau", "xaw", "xay", "xea", "xec", "xed", "xee",
    "xeg", "xei", "xel", "xem", "xen", "xer", "xes", "xet", "xeu", "xew",
    "xey", "xia", "xic", "xid", "xie", "xig", "xil", "xin", "xir", "xis",
    "xit", "xiz", "xla", "xle", "xli", "xlo", "xlu", "xma", "xme", "xmi",
    "xmo", "xmu", "xna", "xne", "xni", "xno", "xnu", "xoa", "xoc", "xod",
    "xoe", "xog", "xoi", "xol", "xom", "xon", "xoo", "xor", "xos", "xot",
    "xou", "xow", "xox", "xoy", "xra", "xre", "xri", "xro", "xru", "xsa",
    "xse", "xsi", "xso", "xsu", "xta", "xte", "xti", "xto", "xtu", "xua",
    "xue", "xui", "xuo", "xuu", "xwa", "xwe", "xwi", "xwo", "xwu", "xxa",
    "xxe", "xxi", "xxo", "xxu", "xya", "xye", "xyi", "xyo", "xyu", "xza",
    "xze", "xzi", "xzo", "xzu", "yab", "yac", "yad", "yae", "yag", "yah",
    "yai", "yal", "yam", "yan", "yar", "yas", "yat", "yau", "yaw", "yay",
    "yea", "yec", "yed", "yee", "yeg", "yei", "yel", "yem", "yen", "yer",
    "yes", "yet", "yeu", "yew", "yey", "yia", "yic", "yid", "yie", "yig",
    "yil", "yin", "yir", "yis", "yit", "yiz", "yla", "yle", "yli", "ylo",
    "ylu", "yma", "yme", "ymi", "ymo", "ymu", "yna", "yne", "yni", "yno",
    "ynu", "yoa", "yoc", "yod", "yoe", "yog", "yoi", "yol", "yom", "yon",
    "yoo", "yor", "yos", "yot", "you", "yow", "yox", "yoy", "yra", "yre",
    "yri", "yro", "yru", "ysa", "yse", "ysi", "yso", "ysu", "yta", "yte",
    "yti", "yto", "ytu", "yua", "yue", "yui", "yuo", "yuu", "ywa", "ywe",
    "ywi", "ywo", "ywu", "yxa", "yxe", "yxi", "yxo", "yxu", "yya", "yye",
    "yyi", "yyo", "yyu", "yza", "yze", "yzi", "yzo", "yzu", "zab", "zac",
    "zad", "zae", "zag", "zah", "zai", "zal", "zam", "zan", "zar", "zas",
    "zat", "zau", "zaw", "zay", "zea", "zec", "zed", "zee", "zeg", "zei",
    "zel", "zem", "zen", "zer", "zes", "zet", "zeu", "zew", "zey", "zia",
    "zic", "zid", "zie", "zig", "zil", "zin", "zir", "zis", "zit", "ziz",
    "zla", "zle", "zli", "zlo", "zlu", "zma", "zme", "zmi", "zmo", "zmu",
    "zna", "zne", "zni", "zno", "znu", "zoa", "zoc", "zod", "zoe", "zog",
    "zoi", "zol", "zom", "zon", "zoo", "zor", "zos", "zot", "zou", "zow",
    "zox", "zoy", "zra", "zre", "zri", "zro", "zru", "zsa", "zse", "zsi",
    "zso", "zsu", "zta", "zte", "zti", "zto", "ztu", "zua", "zue", "zui",
    "zuo", "zuu", "zwa", "zwe", "zwi", "zwo", "zwu", "zxa", "zxe", "zxi",
    "zxo", "zxu", "zya", "zye", "zyi", "zyo", "zyu", "zza", "zze", "zzi",
    "zzo", "zzu"
}

ENG_FREQ = "etaoinshrdlcumwfgypbvkjxqz"

def initial_key(cipher_text):
    counts = [0] * 26
    for ch in cipher_text:
        if 'A' <= ch <= 'Z':
            counts[ord(ch) - ord('A')] += 1
    sorted_indices = sorted(range(26), key=lambda i: counts[i], reverse=True)
    key = [''] * 26
    for i, idx in enumerate(sorted_indices):
        key[idx] = ENG_FREQ[i]
    return "".join(key)

def decrypt(key, cipher_text):
    trans = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", key.upper())
    return cipher_text.translate(trans).lower()

def fitness(decrypted, dictionary, mode):
    if mode == "SPACED":
        return sum(1 for w in decrypted.split() if w in dictionary)
    else:
        score = 0
        for i in range(len(decrypted) - 2):
            if decrypted[i:i+3] in COMMON_TRIGRAMS:
                score += 1
        return score

def solve(cipher_text, mode, dictionary, time_limit=13.0):
    key = list(initial_key(cipher_text))
    best_key = key[:]
    best_dec = decrypt("".join(best_key), cipher_text)
    best_score = fitness(best_dec, dictionary, mode)
    
    start = time.time()
    while time.time() - start < time_limit:
        i, j = random.sample(range(26), 2)
        key[i], key[j] = key[j], key[i]
        dec = decrypt("".join(key), cipher_text)
        sc = fitness(dec, dictionary, mode)
        if sc > best_score:
            best_score = sc
            best_key = key[:]
            best_dec = dec
        else:
            key[i], key[j] = key[j], key[i]
    return "".join(best_key)

def main():
    botname = os.environ.get("BOTNAME")
    if not botname:
        sys.exit(1)

    dict_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dictionary.txt")
    if not os.path.exists(dict_path):
        dict_path = "./dictionary.txt"
    dictionary = load_dictionary(dict_path)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(("localhost", 7474))
    sock.sendall((botname + "\n").encode("ascii"))

    buf = b""
    def read_line():
        nonlocal buf
        while b"\n" not in buf:
            data = sock.recv(4096)
            if not data:
                return None
            buf += data
        line, buf = buf.split(b"\n", 1)
        return line.decode("ascii")

    while True:
        line = read_line()
        if line is None:
            break
        if line.startswith("ROUND "):
            parts = line.split()
            round_num = parts[1]
            mode = parts[2]
            cipher_line = read_line()
            if cipher_line is None or not cipher_line.startswith("CIPHER "):
                break
            cipher_text = cipher_line[7:]
            
            key = solve(cipher_text, mode, dictionary)
            sock.sendall(f"KEY {round_num} {key}\n".encode("ascii"))
            
            reply = read_line()
            if reply and reply.startswith("OK") or reply and reply.startswith("INVALID"):
                pass
            end_line = read_line()
            if end_line and end_line.startswith("END_ROUND"):
                pass
        elif line == "TOURNAMENT_END":
            break

    sock.close()

if __name__ == "__main__":
    main()
