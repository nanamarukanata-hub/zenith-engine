"""文体と表記の警告。誤報の率は evals/bench/style.py で、人の書いた文章に対して測る。"""
import re
import unicodedata

from ..base import norm
from ..lang.text import quote
from .rules import make

STOCK = re.compile(
    r"息を[呑の飲][みんま]|目を(?:見開|丸く|見張)|唇を噛|拳を(?:握|固)|肩をすくめ|眉をひそめ|小さく(?:笑|微笑|頷|うなず|息を)|ふっと(?:笑|息)|"
    r"(?:心臓|鼓動|胸)が(?:跳ね|高鳴|早鐘|締めつけ|締め付け|どきり)|背筋が(?:凍|冷|寒)|言葉を失|頭が真っ白|時が止まっ|空気が(?:凍|張り詰|変わ)|鳥肌が立")
ABSTRACT = re.compile(
    r"(?:静寂|沈黙|空気|時間|想い|思い出|記憶|孤独|絶望|希望|運命|現実|予感|感情)[がは][^。、\n「」]{0,8}?"
    r"(?:落ち|降り|流れ込|満ち|包[みんむ]|支配|張り詰|凍|溶け|横たわ|押し寄せ|忍び寄|絡みつ|突き刺さ|染み込|滲)")
HEDGE = re.compile(r"かのよう|どこか(?![らへにでをの])|なぜか|かすか[にな]|微かに|わずかに|僅かに|何かが|ような気が|という気が|のかもしれな")
CONTRAST = re.compile(r"(?:では|じゃ)なく(?:て)?、|(?:では|じゃ)ない。(?=[^。]{1,30}[だ。])|というより(?:は|も)?、|だけでなく、")
FEELING = re.compile(r"怒り|怒って|怒った|悲し|驚[いきく]|喜[びんぶ]|拒絶|感謝|謝罪|苛立|呆れ|不満|安堵|照れ|寂し|嬉し|戸惑|困惑|動揺|不安|緊張|嫉妬|後悔")
TOLD = re.compile(r"(?:声|口調|言葉|響き)(?:に|は|には)[^。]{0,16}(?:が|を)?(?:滲|含|混じ|宿|込め|こも|帯び|満ち|あふれ)")
SUBJECT = re.compile(r"(彼女|彼|私|俺|僕|わたし|ぼく|おれ|あたし|[一-龠々]{1,5}|[ァ-ヶー]{2,10})[はが]")
REACTION = re.compile(r"目を見開|目を丸く|息を[呑のん]|絶句|言葉を失|驚愕|愕然|呆然|動揺|固ま[っり]|声を上げ|叫ん|叫び|仰天|狼狽|驚い|凍りつ|立ち尽く|息を止め|目を見張|ざわめ")
PRAISE = re.compile(r"素晴らし[いく]|完璧(?:な|だ|に)|天才(?:的|だ)|圧倒的な(?:実力|才能|存在感)|類(?:ま|い)まれ|非の打ちどころ|驚異的|比類な|誰もが(?:認め|魅了|憧れ|その)|皆が魅了|誰からも愛され")
PROOF = re.compile(r"[0-9０-９〇一二三四五六七八九十百千]+[^、。]?|ことで|おかげで|を(?:救|倒|直|解|破)")
MORAL = re.compile(
    r"(?:それ(?:だけ)?(?:は|が|こそ|で)|きっと|たぶん|これ(?:が|こそ)|人(?:は|という)|そう(?:して|やって)?)[^。]{0,40}"
    r"(?:なのだ|のだろう|のだった|なのかもしれない|に違いない|というものだ|十分だった|始まりだった|証だった|意味だった|答えだった)。?$")
SOFT = re.compile(r"静かに|そっと|ゆっくりと?|じっと|ふと|ただ、|やがて、|優しく|穏やかに|ぽつりと|ふわりと")
SIMILE = re.compile(r"まるで|(?:の|る|た|い|かの)よう(?:な|に)(?!し|な)|みたいな|みたいに")
WORDY = [(re.compile(r"することが(?:でき|出来)"), "できる"), (re.compile(r"(?:という|といった)(?:事実|こと)(?:が|を|に)(?:重く|改めて)?"), "名詞か動詞で言い切る"),
         (re.compile(r"を(?:行|おこな)(?:う|い|った|って)"), "動詞にする"), (re.compile(r"に(?:対|たい)して(?:の)?[^。、]{0,6}(?:感情|思い|気持ち)を(?:抱|覚え)"), "何をしたかで見せる"),
         (re.compile(r"ことに(?:気づ|気付)いた。"), "気づいた物をそのまま書く"), (re.compile(r"する(?:の)?を感じ(?:た|て)"), "感じたものを直接書く")]
KANA = re.compile(r"[ぁ-ん]")


def tail(text):
    core = text.rstrip("。！？!?…―」 　")
    for e in ("ていた", "でいた", "だった", "のだ", "ている", "でいる", "である", "なかった", "ない", "ます", "です", "た", "だ", "る"):
        if core.endswith(e):
            return {"でいた": "ていた", "でいる": "ている"}.get(e, e)
    return None


def grams(text):
    text = re.sub(r"[\s、。！？!?「」『』…―]", "", text)
    return {text[i:i + 2] for i in range(len(text) - 1)}


def runs(rows, keys, need):
    """同じ札が need 個以上続く所。段落の切れ目はまたいでよい。"""
    start = 0
    for i in range(1, len(keys) + 1):
        if i == len(keys) or keys[i] is None or keys[i] != keys[start]:
            if keys[start] is not None and i - start >= (need(keys[start]) if callable(need) else need):
                yield rows[start:i]
            start = i


def rhythm(page):
    told, found = page.told(), []

    def add(rule, s, text="", detail=""):
        found.append(make(rule, s.start, text or s.text[:60], detail, end=s.end))

    ends = [tail(s.text) for s in told]
    # 過去形の連続は数えない。人の書いた小説では普通のことで、25,000字に21回鳴った。
    for run in runs(told, [e if e not in ("た", None) else None for e in ends], 4):
        add("same_endings", run[0], " / ".join(s.text[-10:] for s in run[:5]), f"「{tail(run[0].text)}」が{len(run)}文")
    for run in runs(told, [(m[1] if (m := SUBJECT.match(s.text)) else None) for s in told], 3):
        add("same_subject", run[0], " / ".join(s.text[:10] for s in run[:5]))
    for run in runs(told, ["短" if len(s.text) <= 13 else None for s in told], 6):
        add("choppy", run[0], " / ".join(s.text for s in run[:6]))
    once = {}
    for s in told:
        key = norm(s.text)
        if len(key) >= 14 and key in once:
            add("repeated_sentence", s, detail=f"{page.line(once[key])}行目と同じ")
        once.setdefault(key, s.start)
    for a, b in zip(told, told[1:]):
        ga, gb = grams(a.text), grams(b.text)
        if a.para == b.para and min(len(ga), len(gb)) >= 9 and len(ga & gb) / min(len(ga), len(gb)) >= 0.5:
            add("restated", b, f"{a.text[:28]} / {b.text[:28]}")
    chain = []
    for s in [*told, None]:
        if s is not None and len(s.text) <= 24 and REACTION.search(s.text):
            chain.append(s)
            continue
        if len(chain) >= 3:
            add("reaction_chain", chain[0], " / ".join(x.text[:14] for x in chain))
        chain = []
    return found


def density(page):
    """長さの割に多い時だけ知らせるもの。1つずつの良し悪しは決めない。"""
    body = "".join(p.text for p in page.of("tell"))
    size, found = max(1, len(body)), []
    for rule, pattern, least, every in (("stock_reaction", STOCK, 2, 900), ("abstract_subject", ABSTRACT, 1, 2500), ("hedging", HEDGE, 4, 260),
                                        ("contrast", CONTRAST, 3, 450), ("soft_adverbs", SOFT, 5, 220), ("simile_run", SIMILE, 4, 260)):
        hits = [(p, m) for p in page.of("tell") for m in pattern.finditer(p.text)]
        if len(hits) >= least and len(hits) * every > size:
            p, m = hits[0]
            words = [x[0] for _, x in hits]
            found.append(make(rule, p.start + m.start(), quote(p.text, m.start()), f"{size}字に{len(hits)}回：" + "・".join(list(dict.fromkeys(words))[:8]),
                              places=[page.line(p.start + m.start()) for p, m in hits]))
    for p in page.of("tell"):
        for pattern, better in WORDY:
            for m in pattern.finditer(p.text):
                found.append(make("wordy", p.start + m.start(), quote(p.text, m.start()), better))
    for s in page.told():
        if PRAISE.search(s.text) and not PROOF.search(s.text):
            found.append(make("empty_praise", s.start, s.text[:60], end=s.end))
    return found


def shape(page):
    """段落と台詞の並び。"""
    found, body = [], page.body
    first = {}
    for p in page.pieces:
        first.setdefault(p.para, []).append(p)
    kinds, sizes = [], []
    for n in range(len(page.paras)):
        parts = first.get(n, [])
        kinds.append("say" if parts and all(p.kind == "say" for p in parts) else "tell" if parts and all(p.kind == "tell" for p in parts) else "mix")
        sizes.append(sum(len(p.text) for p in parts))
    for run in runs(list(range(len(kinds))), ["say" if k == "say" else None for k in kinds], 12):
        found.append(make("talk_run", page.paras[run[0]][0], "", f"台詞だけの段落が{len(run)}続く"))
    single = ["短" if k == "tell" and sizes[i] <= 22 else None for i, k in enumerate(kinds)]
    for run in runs(list(range(len(kinds))), single, 4):
        found.append(make("one_line_paragraphs", page.paras[run[0]][0], " / ".join(body[slice(*page.paras[n])].strip()[:12] for n in run[:6]), f"{len(run)}段落"))
    i = 0
    while i < len(kinds):
        j = i
        while j + 2 < len(kinds) and kinds[j] == "say" and kinds[j + 1] == "tell" and sizes[j + 1] <= 22 and kinds[j + 2] == "say":
            j += 2
        if (j - i) // 2 >= 3:
            found.append(make("ping_pong", page.paras[i][0], " / ".join(body[slice(*page.paras[n])].strip()[:10] for n in range(i, min(j, i + 7))), f"{(j - i) // 2}往復"))
        i = j + 1
    for a, b in zip(page.pieces, page.pieces[1:]):
        if a.kind == "say" and b.kind == "tell":
            s = next((s for s in page.sentences if s.start == b.start), None)
            if s and (TOLD.search(s.text) and FEELING.search(s.text) or re.match(rf"(?:と|それは|その)[^。]{{0,14}}(?:{FEELING.pattern})[^。]{{0,14}}(?:声|口調|言葉|響き)", s.text)):
                found.append(make("told_feeling", s.start, s.text[:60], end=s.end))
    last = [s for s in page.sentences if s.kind == "tell"][-1:]
    if last and MORAL.search(last[0].text) and page.sentences[-1] is last[0]:
        found.append(make("moral_close", last[0].start, last[0].text[:60], end=last[0].end))
    return found


NOTATION = [("period_in_quote", re.compile(r"。(?=[」』])"), ""), ("space_after_mark", re.compile(r"(?<=[！？])(?=[^！？!?」』）〉》\s　…―ー])"), "　"),
            ("single_mark", re.compile(r"(?<!…)…(?!…)"), "……"), ("single_mark", re.compile(r"(?<![―—─])[―—─](?![―—─])"), "――"),
            ("doubled_mark", re.compile(r"([、。])\1+|、(?=。)"), None), ("half_width", re.compile(r"[ｦ-ﾟ]+|(?<=[ぁ-んァ-ヶ一-龠])[,.!?](?=[ぁ-んァ-ヶ一-龠」\s]|$)"), None)]
WIDE = str.maketrans({",": "、", ".": "。", "!": "！", "?": "？"})


def notation(page, prose=True):
    body, found = page.body, []
    if not KANA.search(body):
        return found
    for rule, pattern, _ in NOTATION:
        for m in pattern.finditer(body):
            found.append(make(rule, m.start(), quote(body, m.start(), 16), end=m.end()))
    for at in page.unclosed:
        found.append(make("unclosed", at, quote(body, at, 20)))
    plain = [(a, body[a] == "　") for a, b in page.paras if body[a:b].lstrip("　 ")[0] not in "「『（#＊*◆◇■□―…—|<" and b - a > 8]
    marked = sum(flag for _, flag in plain)
    if prose and len(plain) >= 3 and 0 < marked < len(plain):
        odd = next(a for a, flag in plain if flag != (marked * 2 >= len(plain)))
        found.append(make("indent", odd, quote(body, odd, 20)))
    return found


def tidy(body):
    """表記だけを、機械で確実に直せるところまで直す。言葉は変えない。"""
    for rule, pattern, new in NOTATION:
        if rule == "doubled_mark":
            body = pattern.sub(lambda m: "" if m[0] == "、" else m[1], body)
        elif rule == "half_width":
            body = pattern.sub(lambda m: m[0].translate(WIDE) if m[0] in ",.!?" else unicodedata.normalize("NFKC", m[0]), body)
        else:
            body = pattern.sub(new, body)
    return body


def house(page, rules):
    """赤入れから学び、作者が採用した規則。ban は正規表現か語。"""
    found = []
    for row in rules:
        if row.get("status", "on") == "off":
            continue
        for word in row.get("ban", []):
            hits = [m.start() for m in re.finditer(re.escape(word), page.body)]
            if hits:
                found.append(make("house_rule", hits[0], quote(page.body, hits[0]), f"{row['id']}：{row['say']}（{len(hits)}か所）"))
    return found


def check(page):
    return [*notation(page), *(rhythm(page) + density(page) + shape(page) if KANA.search(page.body) else [])]

