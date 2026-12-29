"""稿の文が、資料のその行のことを言っているか。言っているなら、言い切りか、打ち消しか、噂か。

形態素解析はしない。資料の文を、人・物・動作の部品に分け、言い換えの群と活用で本文の文に当てる。
"""
from dataclasses import dataclass
import re

from ..base import norm
from ..lang.kana import COUNTERS
from ..lang.lexicon import ROW, forms
from ..lang.polarity import NOT_NEG, negative, polarity
from ..lang.speakers import SELF
from ..lang.trace import COMMON, plain

STOP = COMMON | set("一度 二度 最初 最後 全部 大勢 二人 三人 元 他 別 次 前後 人前 他人 絶対 決 必 誰 皆 時点 途中 直前 直後 毎日 毎回 先 内 外 側 達 様 的 本人 相手 実 同 各 全 毎 初 再 真 名 目 手 口 際 為 後々 其".split())
SOLID = "一-龠々ァ-ヴー"
# 漢字の間の送り仮名。「突き落とす」は1つの動作、「管理局を裏切る」は2つの部品。
JOIN = "いきぎしちりみびえけげせてれめべっんさ"
# 「長い手紙」の「長い」は、名詞の一部ではない。
PLAIN = "長短高低白黒赤青古若深浅重軽強弱熱寒暗明太細広狭遠近速早遅甘苦辛痛丸薄厚固硬柔汚醜鋭鈍良悪大小多少"
TOKEN = re.compile(rf"[{SOLID}]+(?:(?:(?<![{PLAIN}])い|(?!い)[{JOIN}])(?=[一-龠々])[一-龠々]+)*")
COUNT = re.compile(rf"[〇一二三四五六七八九十百千万]+(?:{COUNTERS}|日目|年前|人目)")
# 名詞の前にくっつきやすい、時や様子の言葉。
LEAD = re.compile("(?:毎朝|毎晩|毎夜|毎日|毎週|毎月|毎年|今朝|今夜|今日|昨夜|昨晩|昨日|翌朝|翌日|深夜|早朝|明朝|明日|夜中|当時|現在|以前|最近|突然|結局|実際|全員|一度|二度|再度)(?=.)")
DOING = re.compile(r"を?(?:さ(?:れ|せ)|し(?:た|て|、|。|$)|する|すれ|せ(?:ず|ぬ|よ))|を(?:行|おこな|働|繰り返|続け)")
OKURI = re.compile("[いうえきくけぎぐげしすせちつてっにぬねびぶべみむめりるれんわらかがさざただなばまえっ]")
PARTICLE = re.compile("(?:[をはへやも]|の(?![むみまめ])|に(?![げ])|が(?![りるれっ])|で(?![るき])|と(?![すしさけくぶりれ])|か(?:ら|、|。|$)|まで|より|など|だ(?:$|[。、った])|である)")
CLOSING = re.compile(r"(?:である|であった|だった|です|だ|に(?:なる|なった|就く|つく)|という(?:こと|事実)?|こと|(?:が|も)(?:いる|ある|いた|あった))?[。]?$")
# 「〜とは、思いもしない」は、知らないだけで、中身は起きること。
FACT = re.compile(r"(?:と(?:は|も)?|こと(?:を|は|に|も)?|の(?:を|は|に)?)、?[^。「」]{0,24}?(?:思いもし(?:な|ま)|思わな|知らな|知らず|知る由|知るよし|気づ(?:か|いてい)な|気付(?:か|いてい)な|忘れ|覚えてい|後悔|悔や)")
TALE = re.compile(r"噂|うわさ|評判|伝説|作り話|まるで|夢の|もしや|まさか|疑(?:い|っ|わ)|信じ(?:ていな|られな|な)")
MODAL = re.compile(r"らしい|かもしれ|かも知れ|だろう|でしょう|じゃろう|よう(?:だ|な|に見)|みたい|はず(?:だ|が|は)|と(?:聞|言わ|いわ|囁)|とか|違いない|のでは|ではないか|とは限ら")
ASK = re.compile(r"(?:か|のか|の|って)?[？?]|(?:か|かな|かしら|だろうか|のか)[。、…―]*$")
IFFY = re.compile(r"もし|万一|万が一|たとえ|仮に")
DENY = re.compile(rf"[かがさざたなばまらわいえきぎけげしじせぜちてでにねびべみめりれこ]{{0,3}}(?:ない|なかった|なく(?!て(?:は|も))|ず(?:に|、|。|と)|ぬ(?![ぁ-ん])|ません)(?=[{SOLID}ぁ-ん。、…」]|$)")
MYSELF = rf"(?<![一-龠々])(?:{SELF})(?![一-龠々])"
GENERIC = "人|方|身|者|男|女|猫|犬|奴|やつ|ひと|の|こと|はず|わけ|ん"


@dataclass
class Unit:
    kind: str           # who 人物／noun 物／verb 動作／head 「XはYである」のY
    word: str
    keys: frozenset     # 言い換えの札
    shapes: frozenset   # 本文に出る形
    weight: float
    soft: frozenset = frozenset()   # 「焼け落ちる」の「焼ける」。これだけなら、少し弱い当たり


def shapes(keys):
    return frozenset(s for k in keys for s in (k, *forms(k)) if len(s) > 1)


def verbs(stem, tail):
    """送り仮名の1字目から、もとの動詞の候補を出す。泳＋ぎ → 泳ぐ、食＋べ → 食べる。"""
    first = tail[:1]
    out = {stem + base for base, row in ROW.items() if first in row or first == base}
    if first in "いきぎしちにびみりえけげせてねべめれ":
        out.add(stem + first + "る")
    return out


def unit(kind, word, lexicon, extra=(), weight=None, part=()):
    keys = {word, *extra}
    if kind != "verb" and word not in lexicon.same:
        # 「元飼い猫」の「飼い猫」のように、後ろのまとまりが辞書にあれば、それで引く。
        keys |= {p for p, _, end, _ in lexicon.find(word) if end == len(word) and len(p) > 1}
    for w in list(keys):
        for base in {w, *lexicon.base.get(w, ())}:
            keys |= lexicon.key(base)
    soft = {k for w in part for k in lexicon.key(w)} if any(w in lexicon.same for w in part) else set(part)
    weight = weight or {"verb": 1.2, "head": 1.2}.get(kind, 1.0 if len(word) > 1 else .7)
    return Unit(kind, word, frozenset(keys), shapes(keys), weight, frozenset(soft) - keys)


def first(word):
    """熟した動詞の前半を、もとの形にする。「焼け落ち」→ 焼く・焼ける。"""
    m = re.match(rf"([一-龠々]+)([{JOIN}])[一-龠々]", word)
    return verbs(m[1], m[2]) if m else ()


def cut(body, lexicon):
    """人物の名を抜いた文を、[(種類, 語, 候補, 重み)] に切る。"""
    out, i, source = [], 0, norm(body)
    known = {a: (part, b) for part, a, b, _ in lexicon.find(source)}
    while i < len(source):
        m = TOKEN.match(source, i)
        if not m:
            part, end = known.get(i, ("", 0))
            if len(part) >= 3 and not re.search(f"[{SOLID}]", part):
                out.append(("verb", part, (), None))
                i = end
            else:
                i += 1
            continue
        run, j = m[0], m.end()
        i = j
        run = LEAD.sub("", run, count=1) if LEAD.match(run) else run
        number = COUNT.match(run)
        if number:
            out.append(("noun", number[0], (), .5))
            run = run[number.end():]
        if not run:
            continue
        rest = source[j:]
        if DOING.match(rest) and len(run) > 1 and re.fullmatch("[一-龠々]+", run):
            head, run = run[:-2], run[-2:]
            out += [("noun", head, (), None)] if head else []
            out.append(("verb", run, (), None))
        elif OKURI.match(rest) and not PARTICLE.match(rest):
            # 送り仮名の付く語。前にくっついた名詞は切り離す。
            last = re.search(rf"[一-龠々](?:[{JOIN}][一-龠々]+)*$", run) or re.search("[一-龠々]$", run)
            two = next((run[-k:] for k in (3, 2) if len(run) > k - 1 and any(run[-k:] + rest[:n] in lexicon.same for n in (1, 2, 3))), None)
            stem = two or (run if re.search(f"[{JOIN}]", run) else last[0] if last else run)
            head = run[:-len(stem)]
            out += [("noun", head, (), None)] if head else []
            shape = next((stem + rest[:n] for n in (3, 2, 1) if stem + rest[:n] in lexicon.same), "")
            out.append(("verb", shape or stem + rest[:1], () if shape else tuple(verbs(stem, rest)), None))
            i = j + 1
        else:
            out.append(("noun", run, (), None))
    return out


def units(text, lore, lexicon):
    """資料の文を部品に分ける。"""
    out, rest = [], text
    for who, a, b, _ in sorted(lore.named(text), key=lambda x: -x[1]):
        rest = rest[:a] + "／" * (b - a) + rest[b:]
        if not any(u.word == who for u in out):
            out.append(Unit("who", who, frozenset([who]), frozenset(), .6))
    rest = re.sub("(?:たち|達|ら)(?=[はがをにの])", "", re.sub("／+", "／", rest))
    body = CLOSING.sub("", rest)
    seen, pieces = set(), [p for p in cut(body, lexicon) if p[1] not in STOP and not COUNT.fullmatch(p[1])]
    pieces += [p for p in cut(body, lexicon) if COUNT.fullmatch(p[1])] if len(pieces) > 1 else []
    # 「白露は海の化身である」「ツバメには双子の兄がいる」は、最後の名詞が言いたいこと。
    last = next((n for n in range(len(pieces) - 1, -1, -1) if not COUNT.fullmatch(pieces[n][1])), None)
    for n, (kind, word, extra, weight) in enumerate(pieces):
        if word not in seen:
            seen.add(word)
            nominal = n == last and kind == "noun" and not any(p[0] == "verb" for p in pieces)
            out.append(unit("head" if nominal else kind, word, lexicon, extra, weight, first(word) if kind == "verb" else ()))
    return out


class Line:
    """稿の1文。語、出てくる人物、すぐ前までの人物、話し手。"""

    def __init__(self, piece, lore, lexicon, voice, me=None):
        self.piece, self.text, self.kind, self.voice = piece, piece.text, piece.kind, voice
        source = norm(piece.text)
        self.words = {w for part, a, b, _ in lexicon.find(source) if len(part) > 1 or not re.search("[一-龠々]", source[max(0, a - 1):a] + source[b:b + 1])
                      for w in {part, *lexicon.base.get(part, ())}}
        self.flat = plain(piece.text)
        self.grams = {self.flat[i:i + n] for n in range(2, 9) for i in range(len(self.flat) - n + 1)}
        self.people = lore.named(piece.text)
        me = voice.who if voice else me
        if me:
            taken = {i for _, a, b, _ in self.people for i in range(a, b)}
            self.people = sorted([*self.people, *((me, x.start(), x.end(), x[0]) for x in re.finditer(MYSELF, piece.text) if x.start() not in taken)], key=lambda p: p[1])
        self.here = {w for w, *_ in self.people}
        self.near, self.past = [], []      # 近い前の文に出た人物（新しい順）と、すぐ前の文
        self.memo = {}                     # 部品ごとの当たり。同じ語は、多くの行に出る


def read(page, lore, lexicon, voices, calls=None, pov=None):
    """本文を Line の並びにする。calls は、話し手ごとの {呼び方: 人物}。地の文の一人称は、視点人物のこと。"""
    out, last = [], []
    by = {v.piece.start: v for v in voices}
    said = {s.start: by.get(p.start) for p in page.pieces if p.kind == "say" for s in page.sentences if p.start <= s.start < p.end}
    for s in page.sentences:
        voice = said.get(s.start) if s.kind == "say" else None
        line = Line(s, lore, lexicon, voice, None if s.kind == "say" else pov)
        for word, who in ((calls or {}).get(voice.who, {}) if voice and voice.who else {}).items():
            for x in re.finditer(rf"(?<![{SOLID}]){re.escape(word)}", s.text):
                line.here.add(who)
                if not any(a <= x.start() < b for _, a, b, _ in line.people):
                    line.people = sorted([*line.people, (who, x.start(), x.end(), word)], key=lambda p: p[1])
        line.near = [w for w, para in last if s.para - para <= 3]
        line.past = [x for x in out[-2:] if s.para - x.piece.para <= 1]
        out.append(line)
        now = list(dict.fromkeys([*(w for w, *_ in reversed(line.people)), *([voice.who] if voice and voice.who else [])]))
        last = [*((w, s.para) for w in now), *((w, p) for w, p in last if w not in now)][:6]
    return out


def has(u, line):
    """その部品が、この文にあるか。0〜1。長い語は、一部だけでも少し認める。"""
    if u.kind == "who":
        return 1.0 if u.word in line.here else .8 if u.word in line.near[:3] else 0
    key = (u.kind, u.word, u.keys)
    if key not in line.memo:
        line.memo[key] = _has(u, line)
    return line.memo[key]


def _has(u, line):
    if u.keys & line.words or u.shapes & line.grams or any(len(s) > 8 and s in line.flat for s in u.shapes):
        return 1.0
    if len(u.word) == 1 and u.kind != "verb" and re.search(rf"(?<![一-龠々]){re.escape(u.word)}(?![一-龠々])", line.flat):
        return 1.0
    if u.soft & line.words or any(k in line.grams for k in shapes(u.soft)):
        return .7
    if re.fullmatch(f"[{SOLID}]{{3,}}", u.word):
        if u.word[-2:] in line.grams or len(u.word) > 3 and u.word[:2] in line.grams or re.search(rf"(?:この|その|あの|当)、?{re.escape(u.word[-1])}(?![一-龠々])", line.flat):
            return .6
    return 0


class Where:
    """どの文に、どの語があるか。資料の行ごとに全部の文を見なくて済むようにする。"""

    def __init__(self, lines):
        self.post, self.kept = {}, {}
        for n, line in enumerate(lines):
            for g in {*line.grams, *line.words, *line.flat}:
                self.post.setdefault(g, set()).add(n)

    def near(self, u):
        """その部品がありそうな文の番号。取りこぼさない範囲で絞る。"""
        key = (u.kind, u.word, u.keys)
        if key not in self.kept:
            want = {*u.keys, *u.soft, *shapes(u.soft), *(s[:8] for s in u.shapes), u.word, u.word[:2], u.word[-2:], u.word[-1:]}
            self.kept[key] = set().union(*(self.post[w] for w in want if w in self.post))
        return self.kept[key]

    def lines(self, units):
        return sorted(set().union(*(self.near(u) for u in units if u.kind != "who")))


def spot(u, line):
    """部品が文のどこにあるか。元の文の位置。"""
    found = [s for s in (*u.shapes, *(w for w in line.words if w in u.keys), u.word) if s in line.text] or [s for s in shapes(u.soft) if s in line.text]
    if not found:
        return None
    word = max(found, key=len)
    at = line.text.find(word)
    return at, at + len(word)


def stance(line, a, b):
    """a〜b の語が、どう言われているか。said 言い切り／denied 打ち消し／iffy 仮定／rumor 噂や推測／ask 問い。"""
    if (a, b) not in line.memo:
        line.memo[a, b] = _stance(line, a, b)
    return line.memo[a, b]


def _stance(line, a, b):
    after = line.text[b:]
    if FACT.search(after):
        return "said"
    if IFFY.search(line.text[:a]):
        return "iffy"
    calm = NOT_NEG.sub("〇" * 3, after)
    way = polarity(line.text, a, b)
    if way in ("denied", "tried") or calm == after and DENY.match(after):
        return "denied"
    if way == "unreal" or calm == after and re.match(r"[ぁ-ん]{0,3}(?:たら|だら|れば|なら|ても|でも)(?![ぁ-ん]{0,2}う)", after):
        return "iffy"
    if TALE.search(line.text) or MODAL.search(after[:24]):
        return "rumor"
    return "ask" if ASK.search(after) else "said"


def modifies(line, a, b, who, lore):
    """動作の語が、別の物に掛かっていないか。「死んだ前任者」の死は、前任者のこと。"""
    m = re.match(rf"[ぁ-ん]{{0,3}}[たるいだ]((?:{GENERIC})|[{SOLID}]+)", line.text[b:])
    if not m or re.fullmatch(GENERIC, m[1]):
        return True
    return any(m[1].startswith(w) or w.startswith(m[1]) for w in lore.names.get(who, []))


def about(line, a, b, who, lore):
    """「XはYである」のYが、本人のこととして言われているか。「先生は怪異だ」「怪異の先生」。"""
    after = line.text[b:]
    for w, x, y, _ in line.people:
        if w == who and (y <= a and re.match("(?:って|とは|に)?[はがもの]|って", line.text[y:]) or x >= b and re.match("(?:の|である|だった)$", line.text[b:x] or "の")):
            return bool(re.match(r"(?:だ|な|で|じゃ|なん|として|と(?:いう|は)|に(?:な|就|つ)|[がも](?:い|お|あ|居|有)|、|。|」|$)", after)) or x >= b
    return who in (line.near[:1] or [None]) and bool(re.match(r"(?:だ|な(?:ん|の)|で(?:ある|す|も)|じゃ|に(?:な|就))", after))


def mention(row_units, line, lore, least=.6):
    """(当たりの強さ, 開始, 終了, 言われ方)。言っていなければ None。"""
    total = sum(u.weight for u in row_units)
    marks = [(u, has(u, line)) for u in row_units]
    if not total or not any(h and u.kind != "who" for u, h in marks):
        return None
    # 足りない物は、すぐ前の文にあれば半分だけ数える。
    score = sum(u.weight * (h or (.5 if u.kind == "noun" and any(has(u, x) == 1 for x in line.past) else 0)) for u, h in marks) / total
    if score < least:
        return None
    people = [u for u, h in marks if u.kind == "who"]
    things = [(u, h) for u, h in marks if u.kind == "noun"]
    nouns = [u for u, h in things if h]
    head = next((u for u, h in reversed(marks) if u.kind in ("verb", "head") and h), None)
    if head is None and not (len(nouns) >= 3 or len(nouns) >= 2 and all(h for u, h in marks if u.kind == "who") and score >= .65):
        return None
    if things and not nouns:
        return None
    place = spot(head or nouns[-1], line) or (0, len(line.text))
    if head and not things:
        # 人と動作だけ、人と「怪異である」だけの行。それが本人のことかを確かめる。
        if not people or not any(h for u, h in marks if u.kind == "who"):
            return None
        fits = about if head.kind == "head" else modifies
        if len(people) == 1 and not fits(line, *place, people[0].word, lore):
            return None
    return score, *place, stance(line, *place)


__all__ = ["Line", "Unit", "mention", "negative", "read", "spot", "stance", "units"]
