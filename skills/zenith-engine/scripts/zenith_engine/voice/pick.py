"""見本を選ぶ。その人らしさが出ていて、いまの場面に近く、互いに似ていない台詞を取る。"""
from collections import Counter
import math
import re

from .profile import grams, sentences, thin

MANY = 1200      # 1人について、くわしく比べる台詞の上限
WORD = re.compile(r"(?=([一-龠々ァ-ヴ][一-龠々ァ-ヴーぁ-ん]))")
# 台詞の働き。怒り方・断り方・礼の言い方まで偏りなく見せるために、同じ働きばかりを選ばない。
ACTS = [(name, re.compile(pattern)) for name, pattern in (
    ("問う", r"[？?]|(?:の|か|かい|かね|かな|だろう)$"),
    ("断る・否む", r"(?:いや|いえ|違|ちが|駄目|だめ|ダメ|嫌|断|できな|出来な|ません|まさか)"),
    ("頼む・命じる", r"(?:くれ|ください|下さい|なさい|たまえ|頼|お願い|ろ|え|て)(?:よ|ね|な)?$"),
    ("礼・詫び", r"(?:ありがと|有難|感謝|すま|済ま|ごめん|悪かった|申し訳|恐れ入)"),
    ("昂る", r"[！!]"),
    ("ためらう", r"[…‥]|――"),
)]


def acts(text):
    last = (sentences(text) or [""])[-1]
    return [name for name, pattern in ACTS if pattern.search(text if name in ("断る・否む", "礼・詫び", "昂る", "ためらう") else last)] or ["述べる"]


def words(text):
    """話の中身を表す所だけを取り出す。漢字かカタカナで始まる2字の並び。"""
    return set(WORD.findall(text))


def near(text, query):
    """場面の言葉との重なり。"""
    a, b = words(text), words(query)
    return len(a & b) / math.sqrt(len(a) * len(b)) if a and b else 0.0


def pick(book, who, cast=(), scene="", to=None, mood="", count=8, room=600, shortest=6, longest=90):
    """[(台詞の行, 働き, 直前の相手の行 または None)]。count 本まで、合わせて room 字まで。"""
    ask = f"{scene} {mood}"
    rows = list({r["text"]: r for r in reversed(book.rows(who)) if shortest <= len(r["text"]) <= longest and r["work"] not in book.shut and id(r) not in book.unsure}.values())[::-1]
    if not rows:
        return []
    if len(rows) > MANY:
        # 台詞の多い人は、場面に近い行と、全体から均等に取った行だけを比べる。
        wish = words(ask)
        close = sorted(rows, key=lambda r: -len(wish & words(r["text"])))[:MANY // 3] if wish else []
        rows = list({id(r): r for r in (*close, *thin(rows, MANY - len(close)))}.values())
    others = [w for w in (cast or sorted(book.by, key=lambda w: -len(book.by[w]))) if w != who and book.by.get(w)][:12]
    guess = book.guess([who, *others], least=1)
    mine, rest = guess.vectors[who], Counter()
    for w in others:
        for g, x in guess.vectors[w].items():
            rest[g] += x / len(others)
    best = []
    for n, r in enumerate(rows):
        v = guess.vector(Counter(grams(r["text"])))
        own = sum(x * (mine.get(g, 0) - rest[g]) for g, x in v.items())
        score = own * 12 + near(f"{r['text']} {r['scene']} {r.get('mood', '')}", ask) * 1.5
        score += .6 * bool(to and r.get("to") == to) + .4 * bool(mood and mood in r.get("mood", ""))
        best.append((score, -n, r, v, acts(r["text"])))
    best.sort(key=lambda b: b[:2], reverse=True)
    best = best[:max(60, count * 12)]
    out, used, size = [], Counter(), 0
    while best and len(out) < count:
        def worth(b):
            alike = max((sum(x * o[3].get(g, 0) for g, x in b[3].items()) for o in out), default=0)
            return b[0] - 1.5 * alike - .35 * min(used[a] for a in b[4]) - .1 * max(0, len(b[2]["text"]) - 60) / 30
        top = max(best, key=worth)
        best.remove(top)
        if size + len(top[2]["text"]) > room:
            continue
        size += len(top[2]["text"])
        used.update(top[4])
        out.append(top)
    return [(b[2], b[4][0], book.before(b[2])) for b in out]

