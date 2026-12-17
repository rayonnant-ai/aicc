# bot author: ChatGPT GPT-6.2 Astra (openai/gpt-6.2-astra via OpenRouter)
import os
import socket
import sys
import time
import threading
import math
import random
import re
from collections import Counter, defaultdict

# A frequency prior, supplemented at startup by inflections, prose, and the
# tournament word list. Order matters most at the beginning of the prior.
COMMON = """
the of and to a in that he was it his i you with as had for at on not be she
is but her they him which or from this all by so were my are one me an have
there no said when their them been would who will what if out up about into
than could do man very then more did time now some your like has down only
over its two little other well before must back upon these such how any much
through where should never first even us after great way our see old made
himself most long too came those own may say being again good off went
still men here might know day last go mr away under life thought
while eyes hand same just against three found come take head another place
house work without though nothing face right once every left few part look
mind both always told night ever seen young between get heard door room
something knew yet round end people because each asked name far enough
among quite years mother world nor going why looked things thing felt
heart many dead let almost voice friend father seemed often set country
home moment better put thus hands water less took rather light sat
together next anything having side days love morning wife whom behind half
really words stood give woman until high turned along others fell called
towards course small feet children find once word however best gone
began since whole boy perhaps alone kind cannot near am going short
indeed least sure believe nor open sometimes black white woman girl
letter table money story means wish case true four second full above
walked happy body certain air keep gave talk cried death dark
brought present large held passed given sense state possible knew
saw looking friends within master straight miss missus coming
question answer child ten strange moment coming gentleman business
myself herself itself themselves yourself ourselves himself anything
everything somewhere nothing something neither either hardly already
always suddenly although during instead beside outside inside below
beyond around front across passed sat ran thus rose stood remembered
used use wanted tell want make help leave seems knew says seen
yes done whether soon late real human power common following
times city town family fine ground earth sea street road horse
cold sun fire hard close lips arms chair window wall glass eye
sound half quiet silence deep low ready believe remember able
speak hear thinking understand felt began returned appeared answered
asked replied spoke stopped turned smiled walked reached watched
broke opened closed drew lost kept laid led gone taken brought
fallen written sent stood sitting standing holding living dead
changed wanted coming looking getting doing trying working walking
saying talking waiting saw read might shall ought need please
enough set point until night evening hours hour minute minutes
sister brother son daughter uncle aunt husband cousin king queen
captain doctor lord lady sir madam mary john peter james charles
england london country village garden trees leaves green flowers
spring wind snow winter rain river bank hill sky blue clouds
forest wood field land dark shadow pain blood sleep bed book paper
news second line water sea ship boat island moon star light
summer sound foot path floor step steps stone walls room kitchen
church carriage train station arm shoulder fingers hair skin face
ears mouth nose teeth breath expression manner tone clear voice
dress coat pocket hat clothes shoes smile laugh tear tears fear
doubt hope truth fact idea reason trouble eyes strength beauty
attention surprise care grass brow trouble glance wonder instant
rest past future nature history memory change silence happiness
pleasure surprise feeling feelings longer better worse larger
smaller greater nearer farther other different similar simple
strong pretty sweet beautiful poor rich bright strange pale glad
sorry afraid happy angry sick ill true false bad good easy
difficult impossible possible free full empty clean heavy warm
cool tired silent loud soft rough smooth wide narrow long thin
thick straight quick slow early bitter gentle curious familiar
certain particular natural serious important indeed probably
certainly merely simply slowly quickly quietly exactly especially
perhaps possibly immediately suddenly carefully easily finally
actually apparently frequently nearly hardly scarcely entirely
rather besides elsewhere however meanwhile nevertheless whatever
whenever whoever therefore except though lest unless since until
also almost alone else both either only any anyone everyone
somebody nobody everybody someone somewhere nowhere anywhere
something nothing everything anything whose which whatever whom
o clock today yesterday tomorrow tonight morning afternoon evening
week month year season period hundred thousand million six five
eight seven nine eleven twelve twenty thirty forty fifty sixty
single several first third fourth next final least last former latter
said say speaks speak tell tells ask show think thinks thought
thoughts know knows suppose suppose mean means meant mind minds
forget forgot forgotten understand understood decide wonder let
feel felt live lived lives die died give gives given take takes
taken put puts place get gets got run runs ran walk walks sit
sits sat stand stands stood bring brought send sent come comes
came go goes went gone meet met see sees seen saw hear heard
listen look looks watch wait waited turn turns lift move pass
follow follows enter return stop begin begins began begun finish
start started leave leaves left stay stayed remain stays play
try tries tried find finds found seek sought work works worked
carry carries carried hold held keep kept lead led lose lost win
won touch push pull fall fell rise rose risen raise raised draw
drew drawn open shut close cover cut break broke broken strike
struck reach cross crossed drive drove ride rode run running
explain believe imagine learn learned learnt remember receive
forget choose chose chosen care expect experience discover
allow appear seem seemed become became grow grew grown make
makes made build built write wrote written read reading call
called cry cried shout laugh smile whisper nod shake shook
drink drank eat ate sleep slept wake woke wear wore worn
catch caught seize throw threw thrown hang hung lie lay lain
lay laid buy bought pay paid sell sold spend spent gain offer
promise save fear join watch wish enjoy lead search hide hid
hidden kill fight fought shoot shot teach taught study travel
sing sang fly flew land climb pick reach touch approach
ask deny question reply point observe describe declare notice
answer demand agree refuse accept add continue indicate suggest
consider determine recognize recognise prove prevent remove
carry support supply remain belong suppose prepare permit
arrange obtain settle repeat produce provide form rest order
enter follow examine remember succeed fail manage attempt
lead protect save destroy escape return vanish disappear
pause hesitate murmur mention introduce accompany wander
wonder lean bend bent glance stare gaze hurry hasten rush
shake tremble struggle breathe draw dream dreamt dreamed
youngest eldest younger older ancient modern wild domestic
public private personal entire general special usual ordinary
necessary present absent known unknown probable pleasant
honest fair noble proud safe dangerous lonely lucky quiet
vast distant broad golden gray grey brown yellow red scarlet
pink purple silver white black tall high low short little
big tiny mighty immense huge lovely handsome ugly curious
handsome wonderful dreadful horrible complete perfect chief
proper strange terrible extraordinary remarkable
toward towards forward backward back over under beneath
above beside besides behind before beyond across along around
about within without throughout through upon among amongst
between against near off out upward upwards downstairs upstairs
aside apart away altogether already forever ever again often
sometimes seldom truly greatly nearly fairly presently
directly mostly merely particularly perfectly deeply seriously
usually absolutely naturally suddenly clearly strongly lately
recently afterwards afterwards forth thence hence thus still
fast slowly immediately soon later afterwards straight ahead
north south east west miles mile feet yards inches length
distance direction position corner edge centre center bottom
top middle midst surface boundary horizon
place building houses doorway entrance hall passage staircase
stairs landing bedroom drawing dining study library store shop
office hotel inn palace castle tower bridge square park porch
roof fence gate roof chimney ceiling carpet curtains furniture
seat desk shelf shelves cupboard mirror picture portrait
candle lamp lantern clock bell key lock handle iron chain
machine engine wheel wheels vessel deck mast sail shore coast
ocean lake stream brook valley mountain plain fields farm barn
cattle cow sheep horse dog cat bird birds wings tail animal
horseback saddle driver servant servants stranger companion
visitor guest neighbor neighbour crowd group party company
army soldiers officer guard police government court judge
people person persons population nation nations war peace
science art music song language verse poem author page volume
chapter subject account description record passage letter
note message conversation speech story tale report opinion
discussion judgment decision purpose meaning importance
evidence possibility difference difficulty condition situation
event action result effect cause chance luck fortune accident
danger courage pity shame pride terror horror delight surprise
satisfaction interest joy desire grief sorrow anger temper
affection memory imagination consciousness knowledge sense
impression understanding confidence silence curiosity anxiety
scene view sight presence absence sound noise cry echo
movement motion look manner manner air fashion appearance
dress figure shape form size height weight number quantity
sort kind pair piece bit crowd mass sum total part portion
money price cost gold pound pounds dollars penny account
food bread butter meat wine tea coffee cup plate dinner meal
breakfast lunch hunger table kitchen fire smoke ashes dust
sand earth earth rocks soil trees leaf flower branches branch
roots trunk grass bushes hedge ground mud pool water ice
storm thunder breeze wind rain clouds sunlight dawn dusk
shadow shade darkness sunshine space star stars moon planet
surprise sudden rapidly turning listen silence running coming
illness health physician patient disease fever wound hurt
weekend daybreak midnight autumn march april june july may
sunday monday christmas english french france paris german
american america edward elizabeth george henry william
father papa mother mamma baby parents children ladies women
gentlemen boys girls fellow fellows youth teacher student
school master mistress household family marriage widow
traveller traveler passenger sailor farmer worker workman
captain lieutenant colonel professor detective inspector
scientist lawyer manager director owner visitor assistant
meeting friends people family neighborhood building street
afraid sure afraid serious troubled worried anxious eager
pleasantly astonished surprised astonishment astonish
shining bright burning burn shone shine blazing gleam
glitter flash spread stretch drawn lit lighted lighting
faint faintly scarcely scarcely murmured whispered answered
replied interrupted exclaimed continued remarked observed
added repeated muttered called insisted concluded promised
waited listened discovered watched turned started hurried
glanced nodded smiled laughed paused fell sprang leaped
seized lay glanced stood still presently apparently evidently
extraordinary mysterious mystery curious question suggest
material object objects material system parts process
information research data example current industry world
modern computer technology energy electric electricity car
cars bus bicycle train traffic signal motor truck airplane
telephone phone television radio camera newspaper photograph
economy economic industry business financial political
politics state states social society culture cultural local
community national international president member members
united states american population city cities area county
university college students education school schools history
development important major project problem problems
solution difference order value point character practice
natural animals plants species environment temperature
pressure degree degrees measure miles hours years months
travel country countries continents europe european africa
australia india china japan sea ocean island islands
itself themselves myself yourself ourselves herself himself
youre youll youve theyre theyve theyll were well were
dont cant wont didnt couldnt wouldnt shouldnt isnt arent
wasnt werent havent hasnt hadnt doesnt wasnt im ive ill id
lets theres thats whats hed shed theyd wed dont
"""

PROSE = """
It is a truth universally acknowledged, that a single man in possession of a good fortune, must be in want of a wife. However little known the feelings or views of such a man may be on his first entering a neighbourhood, this truth is so well fixed in the minds of the surrounding families, that he is considered the rightful property of some one or other of their daughters.
My dear Mr Bennet, said his lady to him one day, have you heard that Netherfield Park is let at last? Mr Bennet replied that he had not. But it is, returned she; for Mrs Long has just been here, and she told me all about it. Mr Bennet made no answer. Do not you want to know who has taken it? cried his wife impatiently. You want to tell me, and I have no objection to hearing it.
Alice was beginning to get very tired of sitting by her sister on the bank, and of having nothing to do. Once or twice she had peeped into the book her sister was reading, but it had no pictures or conversations in it, and what is the use of a book, thought Alice, without pictures or conversation? So she was considering in her own mind, as well as she could, for the hot day made her feel very sleepy and stupid, whether the pleasure of making a daisy chain would be worth the trouble of getting up and picking the daisies, when suddenly a White Rabbit with pink eyes ran close by her.
To Sherlock Holmes she is always the woman. I have seldom heard him mention her under any other name. In his eyes she eclipses and predominates the whole of her sex. It was not that he felt any emotion akin to love for Irene Adler. All emotions, and that one particularly, were abhorrent to his cold, precise but admirably balanced mind.
It was the best of times, it was the worst of times, it was the age of wisdom, it was the age of foolishness, it was the epoch of belief, it was the epoch of incredulity, it was the season of light, it was the season of darkness, it was the spring of hope, it was the winter of despair.
Call me Ishmael. Some years ago, never mind how long precisely, having little or no money in my purse, and nothing particular to interest me on shore, I thought I would sail about a little and see the watery part of the world. It is a way I have of driving off the spleen and regulating the circulation.
The small boy standing at the corner of the street had been watching the door of the shop for the better part of an hour. When it opened he turned away and made a great show of looking at something on the other side of the road. But the old gentleman who had been the cause of all this anxiety paid no attention to him. He could hardly have seen him in the darkness, and in any case he had something else on his mind.
There was nothing in the world she wanted more than to sit down with her friends and tell them what had happened. No one would ever believe the story, she knew, unless she told it herself. It would sound like the most extraordinary piece of nonsense. And yet every word of it was true. She could still hear the sound of the stranger's footsteps on the stairs and see the startled expression on his face as he opened the letter.
The country through which they were now travelling was very different from that which they had left behind. Here and there they passed a little group of houses with a few trees growing beside them, but for the most part the land lay open to the sky. At length they came to a river, the waters of which ran so deep and so fast that there was no question of attempting to cross it that night.
I think it would be better, he said at last, if we were to wait until tomorrow. There is no reason why we should be in such a hurry. We have not had anything to eat since breakfast, and there is every prospect of bad weather before the day is out. Now what do you say to that? His companion did not answer immediately. He seemed to be listening to something in the distance.
It was on a cold morning in the middle of December that I first became aware of the change which had taken place in my friend. For several days he had hardly spoken to any member of the family. Even his sister, who had always understood him better than the rest of us, could make nothing of his behaviour. There must be something wrong, she declared, and if only we could find out what it was we might be able to help him.
From the top of the hill we could see the whole town spread out below us. A train was moving slowly along the line towards the station, trailing a long white cloud of smoke behind it. Farther off, beyond the last of the houses, the fields were already darkening in the evening light. We stood for a while without speaking, then turned and began to walk back by the way we had come.
You must not suppose that because I have told you so little of my early life there is nothing worth telling. The truth is that these events happened such a long time ago that I have almost forgotten them. I remember my father at work in the garden and my mother sitting by the window with a book upon her knee. What happened after that is another matter altogether.
The first attempt to measure the distance between these two points was made more than a hundred years ago. At that time very little was known about the nature of the materials with which the investigators had to deal. Their observations were almost entirely confined to what could be seen with the naked eye. Today it is possible to study the structure of an object in far greater detail and to compare the results with those obtained by other methods.
It had never occurred to me that anyone would think of looking for it there. Of course I may be wrong about this, as I have been about so many other things, but I should like to know what you would have done in my place. You would have thought it just as unlikely as I did. In the end it was only by the merest accident that we learned the truth.
"""

ABC = b'abcdefghijklmnopqrstuvwxyz'
ENC = bytes.maketrans(ABC + b' ', bytes(range(27)))
SP = b'\x1a'
READY = threading.Event()
MODEL = None
clock = time.monotonic


def pattern(w):
    return bytes(w.index(c) for c in w)


def language(text):
    # A dense interpolated order-three character model. Each index has
    # four five-bit fields so all windows can later be indexed in parallel.
    mask = (1 << 20) - 1
    counts = [0] * (mask + 1)
    j = 0
    for c in text:
        j = ((j << 5) & mask) | c
        counts[j] += 1
    k = 27
    uni = [0] * k
    bi = [[0] * k for _ in range(k)]
    tri = [[0] * k for _ in range(k * 32)]
    for a in range(k):
        for b in range(k):
            row = tri[32*a+b]
            for c in range(k):
                x = (a << 15) + (b << 10) + (c << 5)
                n = sum(counts[x:x+k])
                row[c] = n
                bi[a][b] += n
                uni[a] += n
    tot = sum(uni) + k
    p1 = [(v+1)/tot for v in uni]
    p2 = [[(bi[a][b]+10*p1[b])/(uni[a]+10) for b in range(k)]
          for a in range(k)]
    p3 = [[0.0]*k for _ in range(32*k)]
    for a in range(k):
        for b in range(k):
            row = tri[a*32+b]
            p3[a*32+b] = [(row[c]+16*p2[b][c])/(bi[a][b]+16) for c in range(k)]
    lut = [0] * (mask + 1)
    pool = list(range(-900, 1))
    for a in range(k):
        for b in range(k):
            for c in range(k):
                x = (a << 15) + (b << 10) + (c << 5)
                p = p3[b*32+c]
                den = tri[32*a+b][c] + 28
                lut[x:x+k] = [pool[max(0, min(900, 900 + round(32*math.log((n+28*q)/den))))]
                               for n, q in zip(counts[x:x+k], p)]
    return lut


class Bonuses(dict):
    def __missing__(self, k):
        return 0


def load_model():
    try:
        build()
    finally:
        READY.set()


def build():
    global MODEL
    rng = random.Random(8231)
    words = {}
    for path in ('dictionary.txt', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dictionary.txt')):
        try:
            with open(path, 'rb') as f:
                for w in f.read().splitlines():
                    if 3 <= len(w) <= 28 and w.isalpha() and w.islower():
                        words[w] = 0.045
            break
        except OSError:
            continue
    base = list(dict.fromkeys(COMMON.encode().split()))
    for i, w in enumerate(base):
        words[w] = 65000/(i+1.1)**1.04
    for w in (b'a', b'i'):
        words[w] = max(words[w], 23000 if w == b'a' else 10500)
    for w in base:
        if len(w) < 3:
            continue
        f = min(160, words[w]*.18)
        root = w[:-1] if w.endswith(b'e') else w
        for v in (w+b's', w+b'es', root+b'ed', root+b'ing', w+b'ly',
                  w+b'er', w+b'est',
                  w[:-1]+b'ies' if w.endswith(b'y') else w+b'ness'):
            if v in words and words[v] < f:
                words[v] = f
    prose = PROSE.encode().lower()
    try:
        from pydoc_data.topics import topics
        docs = '\n'.join(dict.fromkeys(topics.values())).lower().encode('ascii', 'ignore')
    except Exception:
        docs = b''
    def clean(text):
        return b' '.join(re.findall(b'[a-z]+', text.replace(b"'", b'')))
    prose = clean(prose)
    docs = clean(docs)
    for w, n in Counter(docs.split()).items():
        if w in words or (3 <= len(w) <= 18 and n >= 2):
            words[w] = words.get(w, 0) + min(n*.42, 110 if w not in base[:160] else 2000)
    for w, n in Counter(prose.split()).items():
        words[w] = words.get(w, 0) + n*10
    words = {w.translate(ENC): f for w, f in words.items()}
    order = list(words)
    weights = list(words.values())
    sample = SP.join(rng.choices(order, weights=weights, k=335000))
    rare = rng.sample(order, min(45000, len(order)))
    corpus = SP.join((sample, SP.join(rare), docs[:450000].translate(ENC),
                      (prose.translate(ENC)+SP)*10))
    plain = language(corpus.replace(SP, b''))
    spaced = language(corpus)
    total = sum(weights)
    logp = {}
    bonuses = Bonuses()
    pats = defaultdict(list)
    for w, f in words.items():
        s = round(32*math.log(f/total))
        logp[w] = s
        # Compare a dictionary draw with spelling that word using the
        # character model. Both are legitimate ways to generate a token.
        h = (26 << 10) + (26 << 5) + 26
        z = 0
        for c in w+SP:
            h = ((h << 5) & 1048575) | c
            z += spaced[h]
        b = round(32*math.log1p(12*math.exp(min(35, (s-z)/32))))
        if b:
            bonuses[w] = b
        if f >= 0.65 and len(w) <= 20:
            pats[pattern(w)].append(w)
    for ls in pats.values():
        ls.sort(key=logp.__getitem__, reverse=True)
    MODEL = (plain, spaced, logp, bonuses, pats)


def freqkey(text):
    counts = Counter(text)
    order = sorted(range(26), key=lambda i: -counts[i])
    k = bytearray(range(27)) + bytearray(229)
    for i, j in zip(order, b'etaoinshrdlcumwfgypbvkjxqz'):
        k[i] = j-97
    return k


class Puzzle:
    def __init__(self, msg, spaced, end):
        self.text = msg.lower().translate(ENC)
        self.words = self.text.split(SP)
        self.cnt = Counter(self.text.replace(SP, b''))
        self.n = sum(self.cnt.values())
        self.end = end
        self.spaced = spaced
        self.freq = freqkey(self.text)
        self.rng = random.Random(msg)
        plain, space, self.lex, self.bonus, self.pats = MODEL
        self.lut = (space if spaced else plain).__getitem__
        txt = SP+self.text+SP if spaced else self.text
        buf = bytearray(b'\xff') * (4*len(txt))
        buf[::4] = txt
        self.buf = bytes(buf)
        self.nb = 4*(len(txt)-3)
        self.mask = (1 << (8*self.nb))-1
        self.pairs = [(a,b) for a in range(26) for b in range(a)
                      if a in self.cnt or b in self.cnt]
        self.rng.shuffle(self.pairs)
        self.best = self.freq[:]
        self.top = -1e99
        self.bestlm = self.best[:]
        self.lmtop = -1e99
        self.segcache = {}
        self.moves = []
        for w, n in Counter(self.words).items() if spaced else ():
            opts = self.pats.get(pattern(w))
            if opts and len(w) >= 2:
                self.moves.append((w, opts))

    def score(self, k):
        a = int.from_bytes(self.buf.translate(k), 'little')
        z = (((a << 111) | (a << 74) | (a << 37) | a) >> 96) & self.mask
        buf = z.to_bytes(self.nb, 'little')
        if sys.byteorder == 'little':
            v = memoryview(buf).cast('I')
        else:
            import struct
            v = struct.unpack('<%dI' % (self.nb//4), buf)
        s = sum(map(self.lut, v))
        if self.spaced:
            s += sum(map(self.bonus.__getitem__, self.text.translate(k).split(SP)))
        return s

    def seed(self):
        # A small beam of partial bijections from plausible whole words.
        freq = Counter(self.words)
        items = []
        for w, n in freq.items():
            cand = self.pats.get(pattern(w))
            if not cand:
                continue
            letters = list(dict.fromkeys(w))
            pos = [w.index(c) for c in letters]
            items.append((w, n, cand, letters, pos))
        known = set()
        states = [(0, bytes([255])*26, bytes([255])*26)]
        for _ in range(min(23,len(items))):
            if clock() > self.end-.8:
                break
            def rating(item):
                w,n,ls,cs,_ = item
                overlap = sum(c in known for c in cs)
                return (min(6,len(w))*.75 + min(4,len(w)-len(cs))*.9 +
                        min(4,overlap)*1.45 - .95*math.log(len(ls)) +
                        min(3,n-1)*1.7 - max(0,len(w)-9)*.8 +
                        (2 if len(w)==1 else 0))
            j = max(range(len(items)), key=lambda j: rating(items[j]))
            w,n,ls,cs,pos = items.pop(j)
            known.update(cs)
            candidates = []
            for val,k,r in states:
                candidates.append((val-360-min(230,len(w)*17),k,r))
                fixed = [(p,k[c]) for p,c in zip(pos,cs) if k[c]!=255]
                free = [(p,c) for p,c in zip(pos,cs) if k[c]==255]
                if not free:
                    v = w.translate(k + bytes(230))
                    if v in self.lex:
                        candidates.append((val+self.lex[v],k,r))
                    continue
                m = 0
                for v in ls[:480]:
                    if any(v[p]!=x for p,x in fixed) or any(r[v[p]]!=255 for p,c in free):
                        continue
                    k2,r2=bytearray(k),bytearray(r)
                    for p,c in free:
                        k2[c]=v[p]
                        r2[v[p]]=c
                    candidates.append((val+self.lex[v],bytes(k2),bytes(r2)))
                    m+=1
                    if m>=20:
                        break
            candidates.sort(reverse=True)
            seen = set()
            states = []
            for q in candidates:
                if q[1] not in seen:
                    seen.add(q[1])
                    states.append(q)
                    if len(states)>=24:
                        break
        seeds = [self.freq[:]]
        for _,k,_ in states:
            kk=self.freq[:]
            missing=[p-97 for p in b'etaoinshrdlcumwfgypbvkjxqz' if p-97 not in k]
            for c in sorted(range(26),key=lambda c:-self.cnt[c]):
                kk[c]=missing.pop(0) if k[c]==255 else k[c]
            seeds.append(kk)
        return max(seeds,key=self.score)

    def climb(self,k,limit=7):
        s=self.score(k)
        for _ in range(limit):
            if clock()>=self.end-.09:
                break
            base=s
            move=None
            for i,j in self.pairs:
                k[i],k[j]=k[j],k[i]
                ns=self.score(k)
                if ns>s:
                    move=(i,j)
                    s=ns
                k[i],k[j]=k[j],k[i]
            if s==base:
                break
            i,j=move
            k[i],k[j]=k[j],k[i]
        return s

    @staticmethod
    def fit(k,w,v):
        kk=k[:]
        for c,p in zip(w,v):
            if kk[c]!=p:
                j=kk.index(p,0,26)
                kk[j],kk[c]=kk[c],kk[j]
        return kk

    def anneal(self,k,scale,steps):
        rand=self.rng
        choose=rand.choice
        rr=rand.random
        pairs=self.pairs
        s=self.score(k)
        best=k[:]
        top=s
        temp=scale*32
        cool=.035**(1/steps)
        for it in range(steps):
            if not it%64 and clock()>=self.end-.15:
                break
            temp*=cool
            if self.moves and rr()<.085:
                w,opts=choose(self.moves)
                m=min(len(opts),180)
                v=opts[int(m*rr()**2.3)]
                kk=self.fit(k,w,v)
                ns=self.score(kk)
                if ns>=s or rr()<math.exp(max(-80,(ns-s)/temp)):
                    k,s=kk,ns
            else:
                i,j=choose(pairs)
                k[i],k[j]=k[j],k[i]
                ns=self.score(k)
                if ns>=s or rr()<math.exp(max(-80,(ns-s)/temp)):
                    s=ns
                else:
                    k[i],k[j]=k[j],k[i]
            if s>top:
                top=s
                best=k[:]
        return best

    def segment(self,k):
        text=self.text.translate(k)
        if text in self.segcache:
            return self.segcache[text]
        n=len(text)
        val=[0]*(n+1)
        prev=[0]*(n+1)
        get=self.lex.get
        for j in range(1,n+1):
            # A run of unrecognized letters (e.g. a name) can also be used.
            s=val[j-1]-(136 if prev[j-1]<0 else 239)
            b=-1
            for i in range(max(0,j-17),j):
                p=get(text[i:j])
                if p is not None and val[i]+p>s:
                    b=i
                    s=val[i]+p
            prev[j]=b
            val[j]=s
        j=n
        ws=[]
        while j:
            i=prev[j]
            if i<0:
                i=j-1
                while i>0 and prev[i]<0:
                    i-=1
            ws.append(self.text[i:j])
            j=i
        ans=val[-1],ws[::-1]
        if len(self.segcache)>1600:
            self.segcache.clear()
        self.segcache[text]=ans
        return ans

    def refine(self,k,lm):
        # Re-evaluate near neighbours with a word-break model, alternating
        # between finding word boundaries and correcting the substitution.
        seg,ws=self.segment(k)
        s=.50*lm+seg
        for turn in range(5):
            if clock()>self.end-.28:
                break
            trials=[]
            arr=SP.join(ws)
            def test(kk):
                ll=self.score(kk)
                fixed=sum(self.lex.get(w,-135*len(w)-110)
                          for w in arr.translate(kk).split(SP))
                trials.append((fixed+.50*ll,ll,bytes(kk)))
            for i,j in self.pairs:
                k[i],k[j]=k[j],k[i]
                test(k)
                k[i],k[j]=k[j],k[i]
            for w in ws:
                if len(w)<3 or self.lex.get(w.translate(k),-1000)>-325:
                    continue
                opts=self.pats.get(pattern(w),())
                for v in opts[:36]:
                    if sum(x!=y for x,y in zip(v,w.translate(k)))<=2:
                        test(self.fit(k,w,v))
            byword=sorted(trials,reverse=True)
            bylm=sorted(trials,key=lambda q:-q[1])
            seen=set()
            old=s
            for _,ll,kk in byword[:30]+bylm[:10]:
                if kk in seen:
                    continue
                if clock()>self.end-.12:
                    break
                seen.add(kk)
                ss,ww=self.segment(kk)
                ss+=.50*ll
                if ss>s:
                    s,ws,k=ss,ww,bytearray(kk)
            if old==s:
                break
        return s,k,ws

    def run(self):
        rnd=self.rng
        visited=set()
        hits=0
        start=clock()
        for turn in range(10000):
            if clock()>=self.end-.25:
                break
            if turn==0:
                k=self.seed() if self.spaced else self.freq[:]
                if not self.spaced:
                    k=self.anneal(k,3.6+.024*self.n,3700)
            else:
                if turn%5 in (1,3) or turn<4 and self.spaced:
                    k=self.best[:]
                    for _ in range(rnd.randrange(3,10)):
                        i,j=rnd.choice(self.pairs)
                        k[i],k[j]=k[j],k[i]
                    t=1.65+.010*self.n
                elif turn%5==4:
                    k=self.bestlm[:]
                    t=3.4+.020*self.n
                else:
                    k=self.freq[:]
                    for _ in range(12):
                        i,j=rnd.choice(self.pairs)
                        k[i],k[j]=k[j],k[i]
                    t=4.6+.028*self.n
                if self.spaced:
                    t*=1.8
                k=self.anneal(k,t,rnd.randint(2450,4500))
            lm=self.climb(k)
            if lm>self.lmtop:
                self.lmtop=lm
                self.bestlm=k[:]
            signature=self.text.translate(k)
            if signature in visited:
                if signature==self.text.translate(self.best):
                    hits+=1
                if hits>=2 and self.confident and clock()-start>.4:
                    break
                continue
            visited.add(signature)
            if self.spaced:
                s=lm
                ws=self.words
            else:
                if lm<self.lmtop-32*(4+.21*self.n) and turn>0:
                    continue
                s,k,ws=self.refine(k,lm)
            if s>=self.top:
                hits=hits+1 if s==self.top else 0
                self.top=s
                self.best=k[:]
                words=[w.translate(k) for w in ws]
                trusted=sum(len(w) for w in words if self.lex.get(w,-999)>-420)
                unknown=sum(len(w) for w in words if self.lex.get(w,-999)<-505)
                cost=-sum(self.lex.get(w,-155*len(w)-90) for w in words)/(32*self.n)
                self.confident=(trusted>=.83*self.n and unknown<.13*self.n and cost<2.35)
                if trusted>=.96*self.n and unknown==0 and cost<2.12:
                    break
                if self.n>=240 and self.confident and (hits>=1 or trusted>.94*self.n):
                    break
            elif self.confident and self.n>180 and turn>=4:
                break
        return self.best


def main():
    name=os.environ.get('BOTNAME')
    if not name:
        return 1
    with socket.create_connection(('localhost',7474)) as sock:
        sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        sock.sendall(name.encode('ascii')+b'\n')
        t=threading.Thread(target=load_model,daemon=True)
        t.start()
        with sock.makefile('rb') as f:
            while True:
                line=f.readline()
                if not line or line==b'TOURNAMENT_END\n':
                    break
                if not line.startswith(b'ROUND '):
                    continue
                end=clock()+14.12
                _,num,mode,_=line.split()
                line=f.readline()
                if not line:
                    break
                if not line.startswith(b'CIPHER '):
                    continue
                msg=line[7:-1]
                k=freqkey(msg.lower().translate(ENC))
                p=None
                try:
                    if READY.wait(max(0,end-clock()-.6)) and MODEL is not None:
                        p=Puzzle(msg,mode==b'SPACED',end)
                        p.confident=False
                        k=p.run()
                except Exception:
                    if p is not None:
                        k=p.best
                sock.sendall(b'KEY '+num+b' '+bytes(97+x for x in k[:26])+b'\n')
    return 0


if __name__=='__main__':
    sys.exit(main())
