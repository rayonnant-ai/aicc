# bot author: Claude Fable 5.2 (anthropic/claude-fable-5.2 via OpenRouter)
# bot author: Claude (Anthropic)
import os
import sys
import socket
import threading
import time
import math
import random
import gc
from collections import Counter
from itertools import accumulate

gc.disable()

RANKED = """
the and of to a i in was he that it his her you had with as for she not at but be on him my is said me
they all have this from so were by one which there we no or an what would their when them if been out up
could are will who into then do now more like very little man some about did your time know down see over
only its than any before other again never back us thought after can came too how old went here upon come
well made eyes where our has much way mr good face long looked himself just must through hand two away off
think still day head such own go these first am though might dont without room even door nothing should
great right while may get every something make last take being let yet night once always mrs say tell
those life seemed herself young saw going left things got told heard put asked under ever knew look found
another place many moment house took turned mind three people why most miss around home felt hands same
enough soon side thing voice quite work yes between father love mother far because world few dear anything
looking sir oh also white began against done both gave want each small better till woman round stood find
hear whole nor heart years words half men water behind myself light name open rather almost girl perhaps
end new sat lady among part course however cried indeed since morning boy friend word gone kind days
toward towards feet called having does along sure together best children next poor im ill ive thats didnt
cant shall wont couldnt god air high set often suddenly matter whom less speak seen fire feel themselves
keep brought replied passed black lay within sent wife dead already above son table really given several
four street held evening death hour window bed believe arm arms lost fell front help mean nature city
answered sort country hope across others money dark body until past red deep ground cold thus close
question read answer present strange family taken sound itself full earth become kept true land power sea
hard returned child became near business big story letter town says used second rest reason sitting least
saying walked five reached fact wish leave everything alone later walk lips minutes opened standing
stopped ran care feeling king cannot followed bring coming year return making else turn pretty chair seem
call horse wanted hair either tried case line known certain met wall sight fear live floor during point
continued captain doctor master book quiet run times manner person hold blue order appeared short ready
pleasure trouble spoke silence instead wonder laughed observed river church doubt added human low change
chance stand able sun use thinking beautiful laid bad except tone wait talk forward friends ten
immediately soul smile understand comes six state stay expression means late sense show brother sister
uncle aunt length ask public character corner lord hardly garden longer strong road moved sweet neither
happy remember fine girls paper nearly getting quickly entered spirit living afraid law remained
exclaimed sleep besides turning beyond glad tears early giving hours company easy pass gentleman
afternoon green terrible tree trees thousand twenty wood position slowly lived leaving dinner play
happened although fellow started hundred yourself eye try save taking act carried gold attention laugh
wild talking usual figure need follow school meet office heavy lower foot evidently hall drew rose
perfectly sudden simple forth idea married common view party caught interest fall clear learned shook
struck merely step steps generally wouldnt wasnt isnt youre hes shes theyre id youll youve theres whats
lets doesnt havent werent arent shouldnt weve theyd theyll hed hadnt maybe
"""

GENERAL = """
able accept accepted account action actually add address admit advantage adventure advice affair affairs
age ago agree agreed ah ahead alive allow allowed altogether amount ancient angry animal animals anxious
anybody anyone anyway apart appear appearance army arrived art article aside asleep attempt authority
aware awful baby bag ball band bank bare battle bear beat beauty bell belong below bent beside bid bird
birds bit bitter blow blind block blood board boat bold bone bones books boot boots born bottle bottom
bound bow box boys brain branch brave bread break breakfast breast breath bridge brief bright broke
broken brown brush build building built burn burning burst bury bush busy buy cab camp candle cap car
card careful carefully carriage carry castle cat catch cause ceased center centre century certainly
chain chamber changed charge charm cheek cheeks chest chief choice choose christmas circle circumstances
civil claim class clean clever climbed clock closed closely clothes cloud clouds club coat coffee collar
college color colour comfort comfortable command committee companion complete completely concerned
condition conduct confidence conscious consider considerable considered contrary control conversation
cool copy corn cost cottage council count countenance couple courage court cousin cover covered crazy
cream creature creatures crime cross crossed crowd cruel cry crying cup curious curiosity curtain custom
cut daily damp dance danger dangerous dare darkness date daughter dawn deal dearest decided declared
deeply degree delight delicate demanded departure desert deserve desire desk despair determined devil
die died difference different difficult difficulty dignity direct direction directly dirty disappeared
discovered distance distant district divided dog dogs dollars double doubtless dozen drawing drawn
dreadful dream dreams dress dressed drink drive driven drop dropped drove dry due dull dust duty dying
eager ear ears earlier earnest ease easily east eat edge education effect effort eight eighteen elder
eleven empty ended enemy energy engaged enjoy enormous enter entire entirely entrance equal equally
escape especially established estate etc event events everybody everyone everywhere evidence evil
exactly examined example excellent excited excitement excuse exercise existence expect expected
experience explain explained express extent extraordinary extreme extremely faces fail failed faint fair
fairly faith faithful fallen false familiar famous fancy farm farther fashion fast fat fate fault favor
favour fears feelings fellows fence fever field fields fierce fifteen fifty fight fighting figures fill
filled final finally finding finger fingers finish finished firm fish fit fixed flame flash flat flesh
flew flight flower flowers fly folks following fond food fool foolish force forced forehead foreign
forest forget forgive forgot forgotten form formed former fortune forty fought frame frank free freedom
frequently fresh fright frightened fruit fully fun funny furniture further future gain game gate
gathered gay gaze generous gentle gentlemen gently gift glance glanced glass gloomy glory goes golden
goodness government grace gradually grand grandfather grandmother grant grass grateful grave gray grey
greater greatest greatly grew grief grim grown growing guard guess guest guests guide guilty gun habit
habits handed handsome hang hanging happen happiness harm haste hastily hat hate hated heads health heat
heaven heavily height hell helped hence hidden hide hill hills history hit holding hole holy honest
honor honour horrible horror horses hot hotel houses huge humble humor hung hungry hunt hurried hurry
hurt husband ice ideas idle ignorant image imagination imagine importance important impossible
impression inches including increased independent influence information inquired inside instance instant
instantly intended interested interesting interrupted introduced iron island issue jaw job join joined
journey joy judge judgment jumped justice keen keeping key kill killed kindly kindness kingdom kiss
kissed kitchen knee knees knife knock knocked knowing knowledge labor ladies lake lamp lands language
larger latter laughing laughter lead leader leading leaf lean leaned learn leaves led leg legs lest
letters level liberty library lie lies lifted lighted likely liked limbs lines lip list listen listened
listening lit lives lock locked lonely looks loose lose loss lot loud loved lovely lover luck lucky
lying mad madame madam maid main major mamma manage managed march mark marked market marriage marry mass
material matters meaning meant meanwhile measure meat meeting member members memory mention mentioned
mercy mere message middle midnight mile miles military milk million minds mine minute mirror miserable
misery mistake mistress mixed modern moments monsieur month months moon moral moreover mostly motion
mountain mountains mouth move movement moving mud murder murmured music mysterious mystery narrow nation
national native natural naturally neck necessary necessity needed neighbor neighborhood nervous news
newspaper nice nine nobody noble nod nodded noise none noon north nose note notes notice noticed number
numbers nurse object objects obliged occasion occupied occurred ocean odd offer offered officer officers
oil ones opening opinion opportunity opposite ordered orders ordinary original ought ourselves outside
owing owner page paid pain painful pair palace pale papa papers pardon parents park particular
particularly parties parts passage passing passion path patience patient pause paused pay peace peculiar
pen per perfect period permit persons phone picked picture pictures piece pieces pity placed plain
plainly plan plans plant plate played playing pleasant please pleased plenty pocket poet pointed points
police polite political pool popular possible possibly post pound pounds pour poured powerful practical
practice pray prayer precious prefer prepared presence presented presently president press pressed
pretend prevent price pride priest prince princess principal principle prison prisoner private probably
problem proceeded produced professor promise promised proper property proud prove proved provided pull
pulled purpose pushed putting quality quarter queen questions quick quietly race rain raise raised rank
rapidly rare rate reach reading real realized reality reasons receive received recently recognized
record refused regard regarded regular relation relief religion religious remain remark remarked
remarkable remembered remind repeated reply report represented request required respect rested result
rich ride riding ring rise rising risk roads rock rocks rode roll rolled roof rooms root rope rough row
royal rubbed rule running rush rushed sad saddle safe safety sail sake salt sand sank satisfaction
satisfied savage saved scarcely scene scheme science scream search seat seated secret secure seeing seek
seeking seems seized seldom self sell send sensation sentence separate serious seriously servant
servants serve served service settled seven seventy severe shadow shadows shake shame shape share sharp
shining ship ships shirt shoes shone shoot shop shore shot shoulder shoulders shout shouted showed shown
shut sick sides sigh sighed sign signs silent silk silver similar simply sin sing singing single sink
sisters sit situation sixty size skin sky slave sleeping slept slight slightly slipped slow smaller
smell smiled smiling smoke smooth snow social society soft softly soldier soldiers solemn solid somebody
somehow someone sometimes somewhat somewhere song sons sooner sorrow sorry souls sounds south space
spare speaking special speech speed spend spent spirits spite spot spread spring square stage stairs
star stared stars start startled states station steady steel stepped stick stiff stone stones stop store
storm straight stranger stream streets strength stretched strike struggle student study stuff stupid
subject succeeded success successful suffer suffered suffering sufficient suggested suit summer sunday
sunlight sunshine supper supply support suppose supposed surely surface surprise surprised surrounded
suspicion swear swept swift swung sword sympathy system tail tale tall task taste taught tea teach
teacher teeth telephone telling temper tender term terms terror thank thanks thee theirs therefore thick
thin third thirty thoroughly thou thoughts thousands thread threw throat throne throw thrown thy tide
tied tight tiny tired title today toes tomorrow tongue tonight top touch touched tower track trade train
travel treated trembling tremendous trial tribe trick trip troops troubled truly trust truth trying
twelve twice type ugly unable understood uneasy unfortunate unhappy union united universe unknown unless
unusual upper upstairs urged useful useless usually utter utterly vain valley valuable value variety
various vast venture vessel victory village violence violent virtue visible vision visit visitor voices
volume vote voyage wagon waited waiting wake walking walls wander war warm warning wash watch watched
watching waters wave waves ways weak wealth wear wearing weary weather wedding week weeks weight welcome
west western wet whatever wheel whenever wherever whispered whoever wicked wide widow wildly willing win
wind windows wine wings winter wisdom wise wished wishes wit witness woke women won wonderful wondered
wondering wooden woods wore working works worn worry worse worst worth worthy wounded write writer
writing written wrong wrote yard ye yellow yesterday yonder youth yours zero shrug shrugged grin grinned
frown frowned mutter muttered grab grabbed stare glare nod whisper sigh gasp gasped breathe breathed
swallowed blinked squeezed stumbled trembled wrapped dragged slammed tossed tugged yelled snapped
absolutely according achieve activity actual addition afford agreement aim alarm amazing ambition anger
announced annoyed anxiety apparently approach approached argument arrange arrival ashamed assistance
assure assured astonished astonishment attack attend attitude audience average avoid awake basket bath
beast beg begged beginning behave behavior belief bench bend bless blessed blanket bloody board bore
borrow bother brilliant bundle cabin calm candles cards career cash ceiling cell ceremony chapter cheap
cheer cheerful chin chosen clearly cliff cloak cloth coast coin combination commit community compare
complain concern conclusion confess confused connection conscience consequence constant contain content
continue convinced cook corridor country couch crack crept crew critical crown cure curse damage dared
deck declare defense delay deliver depend depth describe described design desperate destroy destroyed
detail details develop development devoted diamond dig dim dining disappointed discover discussion
disease dish dislike display dispute distinct distress disturb divine doorway doubtful draw dread drunk
duke eagerly earl earn echo eighty elbow elegant emotion employed enable encourage endure engine
entertain enthusiasm envy error essential evident exact exchange exist expense experiment explanation
expressed exquisite extra fade failure fairy fame farewell farmer fashionable favorite feast feature
fed fetch fiction fiery fist flag fled flood flung fog fold folly fork fortunate foundation fountain
frozen fury gallant gather gentleness ghost giant glow goal goods governor grasp greet grip gross guilt
hammer handkerchief happily hardship harsh hasten haunted heap hearth hedge heel hero hesitated
highest hint hired hollow honey hopeless host household howl humanity identity ignorance illness
imagined immense impatient impulse incident inclined income increase indifferent individual innocent
inquiry insisted intelligence intelligent intense intention invitation invited jealous jest jewel joke
journal jump junior keeper kettle knight lad lane lantern lap lawn lawyer lazy league leap leather
lecture lesson lid lightning limit linen liquid literature loaf lodge log lord lung machine magic
magnificent mail maintain majesty manners mansion map marble mate meal medicine melancholy merchant
merry method mild mill minister mischief mist moderate modest monster mood mount mouse muscle naked
nearer neat needle neglect nest net noon notion novel oak obey observe obtain occasionally occupy
offended operation oppose orange origin otherwise outer oven overcome pace pack painted painting palm
pan parlor partner passenger pat patch pavement paw peculiar peer perceive performance permission
personal persuade pile pin pink pipe pistol pitch planet platform pleasantly plunge poem poetry poison
pole pond porch port portion portrait possess possession pot pour poverty powder praise preparation
preserve pretended previous print procession profession progress prompt proof proposal propose prospect
protect protection punish pupil pure purple purse pursue puzzle quarrel quarters queer quit rabbit rage
rail range rat raw ray rear recall recover reduce reflect reflection refuse regret reign relative
release rely remove rent repair repeat replace reputation rescue resist resolved responsible restless
retire retreat reveal revenge reward ribbon rid ridiculous rifle roar rob robe romance rotten rub ruin
rumor sack sacred sacrifice sailor sale satisfy scatter scent scholar scorn scratch screen seal season
selfish senior sensible series settle shade shallow sheep sheet shelf shell shelter shift shiver shock
shower shy sight silly sincere skill skirt slender slide slip slope smart snake sob soil sole sorts
spear spell spin splendid split spoil spoon sport stable staff stain stair stamp steam steep stem stern
stir stock stomach stool strain straw stretch string strip stroke structure stuck style substance
suggest suggestion sum superior surround suspect suspected swallow sweat swim swing tap tear temple
tempt tend tent test theory thief thirst thorn threat threaten thumb thunder ticket tie timber tip
tobacco toe tool torn total tough towel toy trace trail trap tray treasure treat treatment tremble
triumph tune twist uniform unlike upset usual vague veil verse victim view vigorous villain visitors
vivid wage waist warn waste weapon weep whip whistle wholly wing wipe wire witch wolf wonderfully wrap
wrist yield
"""

NAMES = """
john mary tom george henry william james elizabeth charles robert david peter paul richard thomas harry
jack alice anne ann emma jane sarah margaret edward arthur joseph michael frank sam ben joe dick bob bill
fred helen kate lucy anna martha ellen philip jim holmes watson smith jones brown london england paris
france america york europe india china rome germany italy spain russia boston chicago washington
california oxford cambridge scotland ireland english french german american british indian roman greek
italian spanish dutch chinese russian christian jewish monday tuesday wednesday thursday friday saturday
january february april june july august september october november december africa egypt japan mexico
canada australia texas virginia atlantic pacific mississippi louis daniel andrew stephen walter albert
alexander anthony christopher martin simon oliver jacob susan emily julia laura grace clara dorothy ruth
catherine caroline charlotte amy nancy betty sophia isabel eleanor edith florence
"""

TOKENS = """
s t d ll ve re m don didn wasn couldn wouldn isn doesn hadn aint oclock maam whos heres youd em ok
"""

MODERN = """
okay yeah hey hi mom dad guy guys kid kids computer email internet tv television movie film camera video
radio plane airport bus truck driver apartment bathroom bedroom pizza beer restaurant bar hospital cop
cops lawyer boss weekend laptop online website data software program percent billion research studies
university students scientists technology climate species team coach player players season league
football baseball basketball parking traffic highway downtown neighborhood grocery supermarket fridge
microwave shower jeans jacket sneakers backpack photo photos app apps network digital media industry
economy economic policy federal local global environment environmental design process project model
analysis results human rights health care medical drug drugs cancer brain cells dna virus disease
patients treatment budget tax taxes jobs workers companies customers products services manager director
meeting schedule interview campaign election candidate senator congress democratic republican minister
parliament european international population culture cultural language theory evidence century decades
recent recently currently increasingly significant major key role impact issue issues challenge
challenges approach strategy focus based related available specific particular likely potential
"""

SAMPLE = """
when the old man came down to the village that morning he found the door of the little shop already open
and a young woman standing behind the counter she looked up at him with a quick smile and asked what she
could do for him he did not answer at once for he had walked a long way and was tired and the sight of
her face had brought back something he thought he had forgotten many years before at last he told her
that he was looking for his brother who had gone away to the city and never written a single letter home
the girl listened quietly and then shook her head she had never heard the name but perhaps her father
would know and she begged him to sit by the fire and wait until he returned
"""

PLAIN_ORDER = [ord(c) - 97 for c in "etaoinshrdlucmwfgypbvkjxqz"]

NSAMP = 300000
TAIL_FRAC = 0.15
A2 = 2.0
A3 = 5.0
A4 = 10.0
FLOOR = -6.0
UNK_BASE = -8.5
UNK_PER = -0.3
UNKC = -5.0
MAXL = 14
CLIMB_T = 6.0
FINAL_T = 9.0
HARD_T = 11.5


def _mk_tr(base):
    t = bytearray(256)
    for i in range(26):
        t[base + i] = i
    t[32] = 26
    return bytes(t)


TR_LOW = _mk_tr(97)
TR_UP = _mk_tr(65)


class Model(object):
    pass


M = Model()
M.ok = False
M.wlp = {}
M.tabS = None
M.tabU = None
M.thrS = -1.5
M.thrU = -1.4
ready = threading.Event()


def load_dictionary():
    paths = ["dictionary.txt"]
    try:
        paths.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "dictionary.txt"))
    except Exception:
        pass
    for p in paths:
        try:
            with open(p, "rb") as f:
                data = f.read()
            return [w for w in data.lower().split() if w.isalpha()]
        except Exception:
            continue
    return []


def build_table(cnt, K):
    K2 = K * K
    K3 = K2 * K
    K4 = K3 * K
    c4 = [0] * K4
    for g, n in cnt.items():
        c4[g[0] * K3 + g[1] * K2 + g[2] * K + g[3]] = n
    c3 = [sum(c4[i:i + K]) for i in range(0, K4, K)]
    c2 = [sum(c3[i:i + K]) for i in range(0, K3, K)]
    c1 = [sum(c2[i:i + K]) for i in range(0, K2, K)]
    tot = sum(c1)
    p1 = [(c1[d] + 0.5) / (tot + 0.5 * K) for d in range(K)]
    p2 = []
    for c in range(K):
        den = c1[c] + A2
        base = c * K
        p2.extend([(x + A2 * y) / den for x, y in zip(c2[base:base + K], p1)])
    p3 = []
    for bc in range(K2):
        den = c2[bc] + A3
        base = bc * K
        cb = (bc % K) * K
        p3.extend([(x + A3 * y) / den for x, y in zip(c3[base:base + K], p2[cb:cb + K])])
    tab = []
    ext = tab.extend
    log = math.log10
    fl = FLOOR
    rowcache = {}
    for abc in range(K3):
        n3 = c3[abc]
        bb = (abc % K2) * K
        if n3 == 0:
            row = rowcache.get(bb)
            if row is None:
                row = [max(fl, log(y)) for y in p3[bb:bb + K]]
                rowcache[bb] = row
            ext(row)
        else:
            base = abc * K
            den = n3 + A4
            ext([max(fl, log((x + A4 * y) / den)) for x, y in zip(c4[base:base + K], p3[bb:bb + K])])
    return tab


def unk_word(w):
    s = (b" " + w + b" ").translate(TR_LOW)
    t = M.tabS
    v = UNK_BASE + UNK_PER * len(w)
    for i in range(len(s) - 3):
        v += t[s[i] * 19683 + s[i + 1] * 729 + s[i + 2] * 27 + s[i + 3]]
    return v


def seg_score(t):
    n = len(t)
    best = [0.0] * (n + 1)
    get = M.wlp.get
    unk = UNKC
    ML = MAXL
    for i in range(1, n + 1):
        b = best[i - 1] + unk
        lo = i - ML
        if lo < 0:
            lo = 0
        for j in range(lo, i):
            v = get(t[j:i])
            if v is not None:
                v += best[j]
                if v > b:
                    b = v
        best[i] = b
    return best[n]


def _precompute():
    rnd = random.Random(20240601)
    dwords = load_dictionary()
    dset = set(dwords)
    wt = {}
    entries = []
    r = 0
    for w in RANKED.split():
        b = w.encode("ascii")
        if not b.isalpha() or b in wt:
            continue
        v = 1.0 / (r + 2.0)
        wt[b] = v
        entries.append((b, v, r >= 90))
        r += 1
    for rank, text, derive in ((1600, GENERAL, True), (2500, NAMES, True), (1500, TOKENS, False),
                               (2800, MODERN, True)):
        v = 1.0 / (rank + 2.0)
        for w in text.split():
            b = w.encode("ascii")
            if not b.isalpha() or b in wt:
                continue
            wt[b] = v
            entries.append((b, v, derive))
    der = {}
    cap = 1.0 / 400.0
    for w, base, derive in entries:
        if not derive or len(w) < 3:
            continue
        cands = [(w + b"s", 0.25), (w + b"es", 0.15), (w + b"ed", 0.2), (w + b"ing", 0.2),
                 (w + b"ly", 0.1), (w + b"er", 0.05), (w + b"est", 0.03), (w + b"ers", 0.03),
                 (w + b"ings", 0.02), (w + b"ness", 0.02), (w + b"less", 0.02), (w + b"ful", 0.02),
                 (b"un" + w, 0.03)]
        last = w[-1:]
        if last == b"e":
            st = w[:-1]
            cands += [(w + b"d", 0.2), (st + b"ing", 0.2), (w + b"r", 0.05), (w + b"st", 0.03)]
        elif last == b"y":
            st = w[:-1]
            cands += [(st + b"ies", 0.25), (st + b"ied", 0.2), (st + b"ily", 0.1), (st + b"ier", 0.03),
                      (st + b"iest", 0.03), (st + b"iness", 0.02)]
        else:
            dbl = w + last
            cands += [(dbl + b"ed", 0.2), (dbl + b"ing", 0.2), (dbl + b"er", 0.03)]
        for c, f in cands:
            if c in wt:
                continue
            if c in dset:
                v = base * f
                if v > cap:
                    v = cap
                if v > der.get(c, 0.0):
                    der[c] = v
        ps = w + b"s"
        if ps not in wt and ps not in dset and ps not in der:
            der[ps] = min(base * 0.03, cap)
    for c, v in der.items():
        if c not in wt:
            wt[c] = v
    mass = sum(wt.values())
    lf = [0.0, 0.02, 0.1, 0.4, 0.8, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.8, 0.6, 0.4, 0.25]
    tail_words = [w for w in dwords if w not in wt]
    if tail_words:
        tw = [lf[len(w)] if len(w) < 15 else 0.12 for w in tail_words]
        s = sum(tw)
        if s > 0:
            scale = TAIL_FRAC * mass / s
            for w, f in zip(tail_words, tw):
                if f > 0:
                    wt[w] = f * scale
    total = sum(wt.values())
    logt = math.log10(total)
    log = math.log10
    M.wlp = {w: log(v) - logt for w, v in wt.items()}

    pop = list(wt.keys())
    cum = list(accumulate(wt.values()))
    sample = rnd.choices(pop, cum_weights=cum, k=NSAMP)
    ts = b" ".join(sample).translate(TR_LOW)
    cntS = Counter(zip(ts, ts[1:], ts[2:], ts[3:]))
    M.tabS = build_table(cntS, 27)
    del cntS, ts
    tu = b"".join(sample).translate(TR_LOW)
    cntU = Counter(zip(tu, tu[1:], tu[2:], tu[3:]))
    M.tabU = build_table(cntU, 26)
    del cntU, tu, sample

    try:
        sb = [w.encode("ascii") for w in SAMPLE.split()]
        nl = sum(len(w) for w in sb)
        tot = 0.0
        for w in sb:
            v = M.wlp.get(w)
            if v is None:
                v = unk_word(w)
            tot += v
        bS = tot / nl
        bU = seg_score(b"".join(sb)) / nl
        M.thrS = max(-2.0, min(-1.5, bS - 0.6))
        M.thrU = max(-1.9, min(-1.4, bU - 0.5))
    except Exception:
        M.thrS = -1.5
        M.thrU = -1.4
    M.ok = True


def precompute():
    try:
        _precompute()
    except Exception:
        M.ok = False
    ready.set()


class NgProblem(object):
    def __init__(self, codes, K, tab):
        self.K = K
        self.tab = tab
        cnt = Counter(zip(codes, codes[1:], codes[2:], codes[3:]))
        G = [(g[0], g[1], g[2], g[3], n) for g, n in cnt.items()]
        self.G = G
        by = [set() for _ in range(27)]
        for i, g in enumerate(G):
            by[g[0]].add(i)
            by[g[1]].add(i)
            by[g[2]].add(i)
            by[g[3]].add(i)
        self.by = by
        self.pc = {}

    def climb(self, key, pairs, hard):
        tab = self.tab
        K = self.K
        K2 = K * K
        K3 = K2 * K
        G = self.G
        pc = self.pc
        by = self.by
        cur = [tab[key[a] * K3 + key[b] * K2 + key[c] * K + key[d]] * n for a, b, c, d, n in G]
        getc = cur.__getitem__
        improved = True
        while improved:
            improved = False
            if time.time() > hard:
                break
            for xy in pairs:
                p = pc.get(xy)
                x, y = xy
                if p is None:
                    idx = sorted(by[x] | by[y])
                    p = pc[xy] = (idx, [G[i] for i in idx])
                idx, gl = p
                old = sum(map(getc, idx))
                key[x], key[y] = key[y], key[x]
                nv = [tab[key[a] * K3 + key[b] * K2 + key[c] * K + key[d]] * n for a, b, c, d, n in gl]
                new = sum(nv)
                if new > old + 1e-7:
                    for i, v in zip(idx, nv):
                        cur[i] = v
                    improved = True
                else:
                    key[x], key[y] = key[y], key[x]
        return sum(cur)


def make_tb(key):
    tb = bytearray(range(256))
    for i in range(26):
        tb[65 + i] = 97 + key[i]
    return tb


def make_word_scorer(ct):
    cnt = Counter(ct.split())
    uniq = list(cnt.keys())
    counts = [cnt[w] for w in uniq]
    joined = " ".join(uniq).encode("ascii")
    memo = {}
    wget = M.wlp.get
    mget = memo.get

    def score(tb):
        tot = 0.0
        for c, w in zip(counts, joined.translate(tb).split()):
            v = wget(w)
            if v is None:
                v = mget(w)
                if v is None:
                    v = memo[w] = unk_word(w)
            tot += c * v
        return tot

    return score


def refine(key, fn, pairs, deadline, eps, base=None):
    tb = make_tb(key)
    best = fn(tb) if base is None else base
    improved = True
    passes = 0
    while improved and passes < 5:
        improved = False
        passes += 1
        for x, y in pairs:
            if time.time() > deadline:
                return best
            ix = 65 + x
            iy = 65 + y
            tb[ix], tb[iy] = tb[iy], tb[ix]
            s = fn(tb)
            if s > best + eps:
                best = s
                key[x], key[y] = key[y], key[x]
                improved = True
            else:
                tb[ix], tb[iy] = tb[iy], tb[ix]
    return best


def freq_key(ordl, rnd, m):
    o = ordl[:]
    if rnd is not None:
        for _ in range(m):
            i = rnd.randrange(25)
            j = i + rnd.randint(1, 3)
            if j > 25:
                j = 25
            o[i], o[j] = o[j], o[i]
    key = [0] * 26
    for i, c in enumerate(o):
        key[c] = PLAIN_ORDER[i]
    return key


def letter_counts(ct):
    letters = ct.replace(" ", "")
    return letters, [letters.count(chr(65 + i)) for i in range(26)]


def fallback_key(ct):
    try:
        letters, counts = letter_counts(ct)
        ordl = sorted(range(26), key=lambda c: -counts[c])
        key = freq_key(ordl, None, 0)
        return "".join(chr(97 + k) for k in key)
    except Exception:
        return "etaoinshrdlucmwfgypbvkjxqz"


def solve(mode, ct, t0):
    spaced = (mode == "SPACED")
    letters, counts = letter_counts(ct)
    N = len(letters)
    if N < 4:
        ordl = sorted(range(26), key=lambda c: -counts[c])
        return freq_key(ordl, None, 0)
    present = [c for c in range(26) if counts[c]]
    ordl = sorted(range(26), key=lambda c: -counts[c])
    pairs = []
    for i in range(26):
        if counts[ordl[i]] == 0:
            break
        for j in range(i + 1, 26):
            pairs.append((ordl[i], ordl[j]))
    if not pairs:
        return freq_key(ordl, None, 0)

    if spaced:
        K = 27
        codes = (" " + ct + " ").encode("ascii").translate(TR_UP)
        prob = NgProblem(codes, 27, M.tabS)
        wfn = make_word_scorer(ct)
        thr = M.thrS
        rp_quick = pairs
        rp_full = pairs
        rp_conf = pairs
        eps = 1e-6
        cheap = True
    else:
        K = 26
        ctb = letters.encode("ascii")
        codes = ctb.translate(TR_UP)
        prob = NgProblem(codes, 26, M.tabU)

        def wfn(tb, _c=ctb):
            return seg_score(_c.translate(tb))

        thr = M.thrU
        R1 = max(3, N // 200)
        R2 = max(10, N // 30)
        rp_quick = []
        for x, y in pairs:
            cx = counts[x]
            cy = counts[y]
            lo = cx if cx < cy else cy
            hi = cy if cx < cy else cx
            if lo == 0:
                if hi <= R1:
                    rp_quick.append((x, y))
            elif lo <= R1 and hi <= R2:
                rp_quick.append((x, y))
        rp_full = pairs if N <= 400 else rp_quick
        rp_conf = rp_full if N <= 250 else rp_quick
        eps = 0.5
        cheap = N <= 160

    rnd = random.Random(N * 7919 + counts[0] * 31 + counts[4])
    hard = t0 + HARD_T
    climb_dl = t0 + CLIMB_T
    final_dl = t0 + FINAL_T
    need = 2 if N >= 500 else 3
    cand = {}
    indep = {}
    refined = {}
    best_sig = None
    best_sc = -1e300
    best_key = None
    it = 0
    npairs = len(pairs)
    while True:
        indep_start = True
        if it == 0:
            key = freq_key(ordl, None, 0)
            pl = pairs
        else:
            if best_key is not None and it % 2 == 1:
                key = best_key[:]
                for _ in range(rnd.randint(2, 5)):
                    x, y = pairs[rnd.randrange(npairs)]
                    key[x], key[y] = key[y], key[x]
                indep_start = False
            else:
                key = freq_key(ordl, rnd, 12)
            pl = pairs[:]
            rnd.shuffle(pl)
        if K == 27:
            key.append(26)
        sc = prob.climb(key, pl, hard)
        k26 = key[:26]
        sig = tuple([k26[c] for c in present])
        if sig not in cand:
            cand[sig] = (sc, k26)
        if indep_start:
            indep[sig] = indep.get(sig, 0) + 1
        if sc > best_sc + 1e-6:
            best_sc = sc
            best_sig = sig
            best_key = k26[:]
            if sig not in refined:
                k2 = k26[:]
                ws = wfn(make_tb(k2))
                conf = (ws / N > thr)
                if conf or cheap:
                    ws = refine(k2, wfn, rp_conf if conf else rp_full, hard, eps, ws)
                    refined[sig] = (ws, k2)
                    if ws / N > thr:
                        return k2
        it += 1
        now = time.time()
        if now > climb_dl:
            break
        if indep.get(best_sig, 0) >= need:
            break

    topk = 4 if N <= 300 else 2
    top = sorted(cand.values(), key=lambda v: -v[0])[:topk]
    bestw = None
    bestk = None
    for sc, k26 in top:
        sig = tuple([k26[c] for c in present])
        if sig in refined:
            ws, k2 = refined[sig]
        else:
            if bestk is not None and time.time() > final_dl:
                break
            k2 = k26[:]
            ws = refine(k2, wfn, rp_full, final_dl, eps, None)
        if bestw is None or ws > bestw:
            bestw = ws
            bestk = k2
    if bestk is None:
        bestk = best_key if best_key is not None else freq_key(ordl, None, 0)
    return bestk


def answer(mode, ct, t0):
    fb = fallback_key(ct)
    try:
        remaining = t0 + 11.0 - time.time()
        if remaining < 0:
            remaining = 0.0
        if not ready.wait(remaining):
            return fb
        if not M.ok:
            return fb
        key = solve(mode, ct, t0)
        out = "".join(chr(97 + k) for k in key[:26])
        if len(out) != 26 or not out.isalpha() or not out.islower():
            return fb
        return out
    except Exception:
        return fb


def connect():
    end = time.time() + 9.0
    while True:
        try:
            return socket.create_connection(("localhost", 7474))
        except OSError:
            if time.time() > end:
                raise
            time.sleep(0.1)


def main():
    name = os.environ.get("BOTNAME", "")
    if not name:
        sys.exit(1)
    sock = connect()
    try:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    except Exception:
        pass
    sock.sendall((name + "\n").encode("ascii"))
    th = threading.Thread(target=precompute)
    th.daemon = True
    th.start()
    f = sock.makefile("rb")
    cur = None
    while True:
        try:
            line = f.readline()
        except Exception:
            break
        if not line:
            break
        line = line.decode("ascii", "replace").rstrip("\n").rstrip("\r")
        if line.startswith("ROUND "):
            t0 = time.time()
            parts = line.split()
            try:
                cur = (int(parts[1]), parts[2] if len(parts) > 2 else "UNSPACED", t0)
            except Exception:
                cur = None
        elif line.startswith("CIPHER"):
            if cur is None:
                continue
            ct = line[7:].strip()
            rn, mode, t0 = cur
            cur = None
            key = answer(mode, ct, t0)
            try:
                sock.sendall(("KEY %d %s\n" % (rn, key)).encode("ascii"))
            except Exception:
                break
        elif line.startswith("TOURNAMENT_END"):
            break
    try:
        sock.close()
    except Exception:
        pass


if __name__ == "__main__":
    main()
