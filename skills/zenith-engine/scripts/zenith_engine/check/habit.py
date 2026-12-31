"""話をまたぐ癖の台帳。1話だけ読めば気にならないが、続けて読むと「またか」と思う所を見つける。

見るのは、終わり方、書き出し、比喩、しぐさ、言い回しの5つ。人の書いた連載でも、この5つはくり返す。
境は evals/craft/run.py で、人の連載で鳴る場面が、どれも1割に届かない所に決めた。
"""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
import re

from ..base import read_text, require
from ..lang.text import Page
from ..store.commit import latest
from ..store.timeline import place
from .rules import make
from .style import MORAL

SKY = "風|雨|雪|霧|雲|空|月|星|日|陽|朝日|夕日|西日|日差し|光|影|夜|朝|闇|波|潮|海|川|灯|灯り|明かり|音|鐘|声|足音|静けさ|静寂|沈黙|匂い|香り|煙|埃|花|葉"
# 最後の節の主語が、空や光や音。「窓の外で、雨がまた強くなった」。
VIEW = re.compile(rf"(?:^|、|の)[^、。の]{{0,8}}?(?<![一-龠])(?:{SKY})(?:が|は|も|だけが|だけは)、?(?![^、。]*、)[^、。]*$")
LEAVE = re.compile(r"(?:歩き(?:出|始|去)|立ち去|(?:去|歩い|出|帰|下り|降り|上っ|登っ|走っ|駆け)て(?:行|いっ|いく)|去っ(?:た|て行|ていっ)|走り(?:出|去)|駆け(?:出|去)|遠ざか|背を向け|後にし|(?:扉|戸|ドア|襖|障子|幕|門|窓|鎧戸)[をが][^、。]{0,6}(?:閉|下ろ|下り|引い))[^、。]{0,8}$")
MIND = re.compile(r"(?:思っ|思う|思わ|思え|考え|感じ|気がし|気がす|気にな|分から|わから|知ら(?:な|ず)|決め|覚悟|信じ|願っ|祈っ|忘れ|覚え(?:て|た)|悔や|悟っ|気づ|気付)[^、。]{0,10}$")
TOLD = re.compile(r"^(?:と|って)?[^。]{0,24}(?:言|云|い)(?:っ|う|い|わ)[^。]{0,10}$|^と[、　]?[^。]{0,24}(?:訊|聞|尋|答|叫|さけ|呟|つぶや|囁|怒鳴|どな|笑)[^。]{0,10}$")
TAG = re.compile(r"^と[^。]{0,16}(?:言|云|い)(?:っ|う)")
VERB = re.compile(r"(?:[いきしちにひみりぎじびえけせてねべめれげぜでっんう]た|んだ|[うくすつぬむるぐぶ])$")
STILL = re.compile(r"(?:[てで](?:い|お)(?:た|る|ます|ました|なかった|ない)|[てで]おり(?:ます|ました)|あった|あり(?:ます|ました)|ある|なかった|ない|(?<![一-龠])い(?:た|る)|(?<!ん)だった|である|でした|です|(?<!ん)だ|らしい|まま|[にとく]な(?:った|る)|ません(?:でした)?)$")
TIME = re.compile(r"^(?:(?:その|あの|翌|次の|前の|同じ|明くる|あくる)(?:日|朝|晩|夜|夕|昼|年|月|週)|(?:朝|昼|夕|晩|夜|明け方|夕方|昼過ぎ|昼すぎ|深夜|真夜中|夜明け前?|正午|午前|午後|[春夏秋冬])(?:、|に|の|は|から|まで|遅く|早く|ごろ|頃|[〇一二三四五六七八九十0-9０-９])|"
                  r"[〇一二三四五六七八九十百0-9０-９]+(?:時|日|月|年|分|か月|ヶ月|週間)|それから|しばらく|やがて|まもなく)")
SOUND = re.compile(r"^[^、。]{0,14}(?:音|ベル|呼び鈴|鐘|サイレン|電話|声|ノック)[がは][^。]{0,14}(?:鳴|した|する|響|聞こえ|止)")
NOUN = re.compile(r"[一-龠々]+|[ァ-ヶー]{2,}")
SIMILE = re.compile(r"(?P<as>まるで|あたかも|さながら)?(?P<v>[^、。「」『』（）\s]{1,20}?)(?P<how>の(?:よう(?:に|な|だ|で|じゃ)|ごと[くき])|みたい(?:に|な|だ|で)|じみた|か(?:の|と思う)ような?|[たぬるうくすつむぶぐ]よう[にな])")
# 比喩の元にならない言葉。「次のように」「人のように見えた」の類。
VAGUE = set("同 同じ 次 前 後 先 今 昔 上 下 右 左 内 外 中 以上 以下 以前 通 例 話 言葉 事 物 者 方 様 風 時 時分 日 毎日 毎朝 毎晩 昨日 今日 普通 普段 平生 私 僕 俺 彼 彼女 自分 貴方 誰 何 何時 何処 人 男 女 本当 当然 別 一人 二人 一 二 三 十 いつも いま ほか もと ふつう ほんとう それ これ あれ ひと とき もの ところ むかし つぎ わたし ぼく おれ あなた みんな".split())
BODY = "目|瞳|眉|瞼|まぶた|睫毛|まつ毛|唇|口|口元|口の端|頬|顎|額|首|首筋|うなじ|肩|胸|手|両手|片手|指|指先|親指|人差し指|掌|手のひら|拳|膝|腕|髪|前髪|襟|襟元|袖|裾|帽子|眼鏡|息|喉|視線|背中|背筋|背|腰|鼻|耳|耳たぶ|頭|顔|頭の後ろ"
KANA = "しか かし すく ひそ すま つい つぐ つむ すぼ ゆる くい こわ そむ みつ すり さす なで こす はら ふさ ふる まく たた なめ ねじ ひね しぼ ほぐ ゆら のば そら ぬぐ にぎ さら ほて うず くじ とが ふく もた うな たわ あお".replace(" ", "|")
GESTURE = re.compile(rf"(?P<part>{BODY})(?:の[^、。「」]{{1,4}})?を(?:[^、。「」\n]{{1,6}}?[でにとく])?(?P<verb>[一-龠々](?=[ぁ-ん])(?![でにのをがはもへと])|(?:{KANA})(?=[ぁ-ん]))")
# 人の連載でも場面の数%に出る、ありふれたしぐさ。これだけは、もう1回多く重なるまで知らせない。
USUAL = {("首", "振"), ("首", "かし"), ("首", "傾"), ("息", "つい"), ("手", "振"), ("顔", "しか"), ("顔", "みつ"), ("口", "利"), ("顔", "そむ"), ("肩", "すく"), ("頭", "下"), ("顔", "上"), ("目", "閉"), ("口", "つぐ"), ("耳", "すま")}
DULL = set("見 持 取 入 出 向 置 掛 合 離 開 貸 借 使 引 通 打 知 覚 失 有 無 言 云 聞 食 飲 洗 切 待 来 行 受 渡 与 加 付 着 脱 拭 並 指 示 立 認".split())
MARK = re.compile(r"[、。！？!?…―「」『』（）\s]")
SKIPS = re.compile("[\0、。！？!?…―「」『』（）\\s]")
SKIP = frozenset("\0、。！？!?…―「」『』（）\t\n\v\f\r\x1c\x1d\x1e\x1f \x85\xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000")
KEYS = re.compile(r"[一-龠々ァ-ヶ]")


@dataclass
class Trace:
    """1話から取り出した、くり返されやすい所。"""
    name: str
    opens: str = ""
    closes: str = ""
    first: str = ""
    last: str = ""
    similes: dict = field(default_factory=dict)     # 比喩に使った物 → (位置, 引用)
    gestures: dict = field(default_factory=dict)    # (体の部分, 動き) → (位置, 引用)
    clauses: list = field(default_factory=list)     # 地の文：(句読点を外した文, 位置, 元の文)
    wholes: set = field(default_factory=set)        # 句読点に挟まれた1まとまり

    def grams(self):
        if not hasattr(self, "_grams"):
            self._grams = {b[i:i + LONG] for b, *_ in self.clauses for i in range(len(b) - LONG + 1)}
        return self._grams

    def strong(self):
        """文法の切れ端ではないと、それだけで言える句。"""
        if not hasattr(self, "_strong"):
            self._strong = {c for c in self.wholes if (n := len(KEYS.findall(c))) >= 4 or n >= 3 and len(c) >= LONG + 2}
        return self._strong


def core(text):
    return text.rstrip("。！？!?…―」 　")


def closing(page):
    """終わり方の種類と、最後の文。"""
    if not page.sentences:
        return "", ""
    s = page.sentences[-1]
    text, before = core(s.text), page.sentences[-2] if len(page.sentences) > 1 else None
    if s.kind == "say" or before and before.kind == "say" and TOLD.search(text):
        return "台詞", s.text
    if MORAL.search(s.text):
        return "総括", s.text
    if s.kind == "think" or MIND.search(text):
        return "思い", s.text
    if s.text.rstrip().endswith(("か。", "？", "?")):
        return "問い", s.text
    if LEAVE.search(text):
        return "立ち去る", s.text
    if VIEW.search(text):
        return "景色や音", s.text
    if STILL.search(text):
        return "説明", s.text
    if VERB.search(text):
        return "しぐさ", s.text
    return "名詞止め" if re.search(r"[一-龠ァ-ヶー々]$", text) else "説明", s.text


def opening(page):
    """書き出しの種類と、最初の文。"""
    if not page.sentences:
        return "", ""
    s = page.sentences[0]
    text = core(s.text)
    if s.kind != "tell":
        return "台詞", s.text
    if TIME.search(s.text):
        return "時刻", s.text
    if SOUND.search(s.text):
        return "物音", s.text
    if VIEW.search(text):
        return "景色", s.text
    if STILL.search(text):
        return "説明", s.text
    if VERB.search(text):
        return "動き", s.text
    return "名詞止め" if re.search(r"[一-龠ァ-ヶー々]$", text) else "説明", s.text


def vehicle(m):
    """比喩に使った物の組。「濡れた紙のように」も「紙みたいな」も、紙。

    「〜するように」は、目的や様子を言うだけのことが多いので、「まるで」が付く時だけ比喩と見る。
    """
    if m["how"][0] in "のみじ":
        last = re.split(r"[をがはにでとも]", m["v"])[-1]
        if re.match(r"(?:こ|そ|あ|ど)の", last):
            return None
        words = [w for w in NOUN.findall(last) if plain(w)]
        return (words[-1],) if words else (last,) if len(last) >= 2 and not NOUN.search(last) and last not in VAGUE else None
    words = [w for w in NOUN.findall(m["v"]) if plain(w)]
    return tuple(words[-3:]) if len(words) > 1 and m["as"] else None


def plain(word):
    return word not in VAGUE and not re.fullmatch(r"[〇一二三四五六七八九十百千万何数]+.?", word)


def alike(a, b):
    """同じ比喩か。物1つなら同じ物、文の形なら2つ以上の物が重なること。"""
    return a == b if 1 in (len(a), len(b)) else len(set(a) & set(b)) >= 2


def flat(text, names):
    """句読点を外し、人名を1字の印に替えた文と、元の位置。"""
    for n in names:
        text = text.replace(n, "＊" + "\0" * (len(n) - 1))
    kept = [i for i, c in enumerate(text) if c not in SKIP]
    return SKIPS.sub("", text), kept


def trace(body, name="", names=()):
    """names は人物の名。人名の重なりを、言い回しの癖と取り違えないために外す。"""
    page = body if isinstance(body, Page) else Page(body)
    names = sorted({n for n in names if n and n in page.body}, key=len, reverse=True)
    t = Trace(name)
    t.opens, t.first = opening(page)
    t.closes, t.last = closing(page)
    for p in page.of("tell"):
        for m in SIMILE.finditer(p.text):
            v = vehicle(m)
            if v and v[0] not in names:
                t.similes.setdefault(v, (p.start + m.start(), m[0]))
        for m in GESTURE.finditer(p.text):
            if m["verb"] not in DULL:
                t.gestures.setdefault((m["part"], m["verb"]), (p.start + m.start(), m[0] + re.match(r"[ぁ-ん]{0,3}", p.text[m.end():])[0]))
    for s in page.told():
        body, at = flat(s.text, names)
        if len(body) >= LONG and not TAG.match(s.text):
            t.clauses.append((body, [s.start + i for i in at], s.text))
            t.wholes |= {c for c in (flat(part, names)[0] for part in MARK.split(s.text)) if len(c) >= LONG - 1 and len(KEYS.findall(c)) >= 2}
    return t


LONG = 10           # 言い回しとして突き合わせる長さ
SAME = 3            # 同じ種類の終わり方・書き出しが、これだけ続いたら知らせる
NEAR = 3            # 比喩を見比べる、前の話の数
LATELY = 4          # しぐさを見比べる、前の話の数
FAR = 10            # 言い回しを見比べる、前の話の数
ENDS = ("しぐさ", "総括", "景色や音", "立ち去る", "問い", "思い", "名詞止め")        # 台詞と説明は、続いても目立たない
STARTS = ("時刻", "台詞", "景色", "物音", "名詞止め")                                # 動きと説明も同じ
LEAD = re.compile(r"^(?:[はがをにでとのもへてた]|から|まで|して|った)+(?![ぁ-ん])")


def heavy(part, strong, sizes):
    """言い回しと呼べる重なりか。文法の切れ端や、筋の事実をもう一度言う所は、人の連載でもよく重なる。

    strong は句の集まり、sizes はその長さ。句の数だけ回さず、part の切れ端のほうを引く。話が増えても、手間は増えない。
    """
    return (len(LEAD.sub("", part)) >= LONG + 3 and len(KEYS.findall(part)) >= 3
            or any(part[i:i + n] in strong for n in sizes for i in range(len(part) - n + 1)))


def shared(now, past):
    """前の話と重なる言い回し：(位置, 引用, 重なる話)。"""
    both = set().union(*(now.grams() & t.grams() for t in past))
    for body, at, _ in now.clauses if both else ():
        i = 0
        while i <= len(body) - LONG:
            if body[i:i + LONG] not in both:
                i += 1
                continue
            old = [t for t in past if body[i:i + LONG] in t.grams()]
            size = LONG
            while i + size < len(body) and any(body[i + size - LONG + 1:i + size + 1] in t.grams() for t in old):
                size += 1
            strong = set().union(*(t.strong() for t in (now, *old)))
            if heavy(body[i:i + size], strong, set(map(len, strong))):
                yield at[i], body[i:i + size].replace("＊", ""), old
            i += size


def compare(now, past):
    """この話と、前の話の並び（古い順）を比べる。(規則, 位置, 引用, 説明) の並び。"""
    out = []
    for rule, what, text, kinds in (("habit_closing", "closes", "last", ENDS), ("habit_opening", "opens", "first", STARTS)):
        row = [*past[-(SAME - 1):], now]
        if len(row) == SAME and getattr(now, what) in kinds and len({getattr(t, what) for t in row}) == 1:
            out.append((rule, None, getattr(now, text), f"「{getattr(now, what)}」が{SAME}場面続いている：" + "／".join(f"{t.name}「{getattr(t, text)[-24:] if what == 'closes' else getattr(t, text)[:24]}」" for t in row[:-1])))
    for key, (at, quote) in now.similes.items():
        old = [(t, q) for t in past[-NEAR:] for k, (_, q) in t.similes.items() if alike(key, k)]
        if old:
            out.append(("habit_simile", at, quote, f"{old[-1][0].name}でも「{old[-1][1]}」"))
    for key, (at, quote) in now.gestures.items():
        old = [t for t in past[-LATELY:] if key in t.gestures]
        if len(old) >= 2 + (key in USUAL):
            out.append(("habit_gesture", at, quote, f"直前{len(past[-LATELY:])}場面のうち{len(old)}場面にも：" + "／".join(f"{t.name}「{t.gestures[key][1]}」" for t in old[-2:])))
    for at, quote, old in shared(now, past[-FAR:]):
        out.append(("habit_phrase", at, quote, f"{old[-1].name}にも、同じ言い回しがある"))
    return out


# --- 作品の中で使う ---------------------------------------------------------
def terms(work):
    """人物、物、伏線の目印。くり返し出て当たり前の語なので、言い回しの重なりから外す。"""
    return [*(n for who in work.people for n in work.names(who)), *(n for row in work.stock.values() for n in (row["name"], *row.get("aka", []))),
            *(row["w"] for row in work.words), *(t["word"] for t in work.threads.values() if "word" in t)]


def settled(work):
    """正本に書いてあるしぐさ。その人の決まった癖なので、くり返してよい。"""
    said = [*(f["text"] for f in work.facts.values()), *(t["text"] for t in work.threads.values()),
            *(str(x) for p in work.people.values() for x in (p.get("voice", ""), p.get("note", ""), *p.get("look", {}).values()))]
    return {(m["part"], m["verb"]) for x in said for m in GESTURE.finditer(x)}


def sheet(work, key, body):
    return Page(body)


def scenes(work, before=None, branch=None):
    """作品の場面の跡を、読む順で。確定稿が無ければ、いまの稿を使う。"""
    names, lineage, out = terms(work), work.lineage(branch), []
    cards = [c for c in work.cards.values() if c.get("branch", work.branch) in lineage and (before is None or place(c["at"]) < before)]
    for card in cards if before is None else cards[-FAR:]:
        body = latest(work, card["id"])
        if body is not None and body.strip():
            out.append(trace(sheet(work, card["id"], body), card["id"], names))
    return out


def others(work, count=None):
    """zenith.json の habits に書いた、前の作品の跡。その続きとして、いまの作品を読む。"""
    from ..store import Work
    out = []
    for given in work.config.get("habits", []):
        path = (work.root / given).resolve()
        if (path / "zenith.json").is_file():
            require(path != work.root, "zenith.json：habits に、この作品自身がある")
            other = Work(path)
            found = scenes(other)
            for t in found:
                t.name = f"『{other.config['title']}』{t.name}"
        else:
            files = sorted(path.glob("*.txt")) if path.is_dir() else [path] if path.is_file() else []
            require(files, f"zenith.json：habits の {given} に、本文（.txt）が無い")
            found = files_of(files[-count:] if count else files)
        out += found
    return out[-count:] if count else out


def files_of(paths, names=()):
    return [trace(read_text(p), Path(p).stem, names) for p in paths]


def past(work, card=None):
    """この場面の前に読まれる場面の跡。"""
    own = scenes(work, place(card["at"]) if card else None, card.get("branch") if card else None)[-FAR:]
    return [*(others(work, FAR - len(own)) if len(own) < FAR and work.config.get("habits") else []), *own]


def check(work, card, page):
    old = past(work, card)
    if not old:
        return []
    now, fixed, out = trace(page, card["id"], terms(work)), settled(work), []
    for t in (now, *old):
        t.gestures = {k: v for k, v in t.gestures.items() if k not in fixed}
    for rule, at, quote, detail in compare(now, old):
        if at is None:
            s = page.sentences[-1 if rule == "habit_closing" else 0]
            at = s.start
        out.append(make(rule, at, quote[-40:] if rule == "habit_closing" else quote[:40], detail))
    return out


def advice(work, card=None):
    """書く前に渡す一言。前の場面と続けないほうがよい所だけを挙げる。"""
    old = past(work, card)
    if not old:
        return []
    out, fixed = [], settled(work)
    for what, text, kinds, title, other in (("closes", "last", ENDS, "終わり", "言いかけの台詞、外から来た知らせ、残った用事など、別の切り方にする"),
                                            ("opens", "first", STARTS, "始まり", "動作の途中、相手の一言、物の具合など、別の入り方にする")):
        kind, row = getattr(old[-1], what), 1
        while row < len(old) and getattr(old[-1 - row], what) == kind:
            row += 1
        if kind in kinds and (row > 1 or what == "closes"):
            said = getattr(old[-1], text)
            out.append(f"{title}：直前の{f'{row}場面は、どれも' if row > 1 else '場面は'}「{kind}」（{said[-30:] if what == 'closes' else said[:30]}）。{other}")
    used = list(dict.fromkeys("・".join(k) for t in old[-NEAR:] for k in t.similes))
    if used:
        out.append(f"もう使った比喩：{'、'.join(used[-8:])}。同じ物にたとえない")
    count = Counter(k for t in old[-LATELY:] for k in t.gestures if k not in fixed)
    worn = [next(t.gestures[k][1] for t in reversed(old) if k in t.gestures) for k, n in count.items() if n >= 2 + (k in USUAL)]
    if worn:
        out.append(f"続けて出ているしぐさ：{'、'.join(worn)}。別の動きにする")
    return out


# --- 台帳 -------------------------------------------------------------------
# 人の連載5作（evals/craft/serials.json の dev）での、作品ごとの割合の幅。％。
HUMAN = dict(closes={"説明": (6, 60), "台詞": (6, 57), "しぐさ": (13, 43), "問い": (0, 13), "思い": (0, 9), "立ち去る": (0, 2), "名詞止め": (0, 1), "景色や音": (0, 1), "総括": (0, 0)},
             opens={"説明": (29, 54), "動き": (17, 40), "台詞": (6, 35), "時刻": (4, 10), "名詞止め": (0, 8), "景色": (0, 2), "物音": (0, 1)})


def repeated(traces):
    """2つ以上の場面にある言い回し：(言い回し, 場面の名前)。"""
    once, twice, where, out = set(), set(), defaultdict(set), {}
    for t in traces:
        twice |= once & t.grams()
        once |= t.grams()
    for n, t in enumerate(traces):
        for g in twice & t.grams():
            where[g].add(n)
    strong = {c for t in traces for c in t.strong()}
    sizes = sorted(set(map(len, strong)))
    for n, t in enumerate(traces):
        for body, *_ in t.clauses:
            i = 0
            while i <= len(body) - LONG:
                size, home = LONG, where.get(body[i:i + LONG])
                if home is None:
                    i += 1
                    continue
                while i + size < len(body) and (then := where.get(body[i + size - LONG + 1:i + size + 1])) and len(both := home & then) > 1:
                    home = both
                    size += 1
                if heavy(body[i:i + size], strong, sizes):
                    out.setdefault(LEAD.sub("", body[i:i + size]).replace("＊", ""), set()).update(home)
                i += size
    return sorted(((k, [traces[n].name for n in sorted(v)]) for k, v in out.items()), key=lambda x: (-len(x[1]), -len(x[0])))


def ledger(traces):
    """続けて読んだ時の癖のまとめ。"""
    size, out = len(traces), dict(場面=len(traces))
    lean = []
    for what, title, kinds in (("closes", "終わり方", ENDS), ("opens", "書き出し", STARTS)):
        rows = []
        for kind, n in Counter(getattr(t, what) for t in traces).most_common():
            low, high = HUMAN.get(what, {}).get(kind, (0, 0))
            rows.append(f"{kind} {n}（{n / size:.0%}。人の連載では {low}〜{high}%）")
            if kind in kinds and size >= 8 and n / size * 100 > high + 10:
                lean.append(f"{title}が「{kind}」に偏っている（{size}場面のうち{n}）")
        out[title] = rows
    least = max(2, round(size * 0.1))
    similes = defaultdict(list)
    for t in traces:
        for k, (_, quote) in t.similes.items():
            similes["・".join(k)].append(f"{t.name}「{quote}」")
    gestures = defaultdict(list)
    for t in traces:
        for k, (_, quote) in t.gestures.items():
            gestures[k].append((t.name, quote))
    out["同じ比喩"] = ["／".join(v[:6]) for _, v in sorted(similes.items(), key=lambda x: -len(x[1])) if len(v) >= 2][:12]
    out["同じしぐさ"] = [f"{v[-1][1]}：{len(v)}場面（{'、'.join(n for n, _ in v[:8])}）" for k, v in sorted(gestures.items(), key=lambda x: -len(x[1])) if len(v) >= least + (k in USUAL)][:12]
    out["同じ言い回し"] = [f"{k}：{'、'.join(v[:6])}" for k, v in repeated(traces)][:20]
    out["偏り"] = lean
    return {k: v or "なし" for k, v in out.items()}
