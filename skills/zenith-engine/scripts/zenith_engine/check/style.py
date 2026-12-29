"""文体と表記の警告。

文体で見るのは4つだけ。同じ文末、同じ主語、比喩の数、ぼかす語などの16本は、公有の小説と AI の稿で比べ、
人のほうでよく鳴るか、差が無かったので外した。残した物の鳴り方は evals/craft/style.py で測る。
"""
import re
import unicodedata

from ..lang.text import quote
from .rules import make

FEELING = re.compile(r"怒り|怒って|怒った|悲し|驚[いきく]|喜[びんぶ]|拒絶|感謝|謝罪|苛立|呆れ|不満|安堵|照れ|寂し|嬉し|戸惑|困惑|動揺|不安|緊張|嫉妬|後悔")
TOLD = re.compile(r"(?:声|口調|言葉|響き)(?:に|は|には)[^。]{0,16}(?:が|を)?(?:滲|含|混じ|宿|込め|こも|帯び|満ち|あふれ)")
MORAL = re.compile(
    r"(?:それ(?:だけ)?(?:は|が|こそ|で)|きっと|たぶん|これ(?:が|こそ)|人(?:は|という)|そう(?:して|やって)?)[^。]{0,40}"
    r"(?:なのだ|のだろう|のだった|のかもしれない|に違いない|というものだ|十分だった|始まりだった|証だった|意味だった|答えだった)。?$")
KANA = re.compile(r"[ぁ-ん]")
TASTE = ("told_feeling", "moral_close", "one_line_paragraphs", "choppy", "same_ending", "clipped_talk", "short_run")     # 表記でない規則
BRIEF, ROW = 10, 3      # 短い文の字数と、続いてよくない数
# 下の境は、人の小説183場面と AI の39稿の間に置いた。人は95%が平均25字以上、AI は95%が22字以下。
MEAN, ENOUGH, PLAIN, SAME = 22, 25, 18, 4      # 地の文の平均の字数／数える文の数／短いと見る字数／同じ文末が続いてよくない数
# 戦いの場面では、短く切る文がふつうなので、知らせない規則。
BRISK = ("choppy", "short_run", "one_line_paragraphs", "clipped_talk")
LONG, QUIP, TALKS = 30, 10, 12                 # 長い台詞の字数／一言の字数／数える台詞の数
CLOSE = [("た", re.compile(r"(?<!ま)(?<!た)[ただ]$")), ("る", re.compile(r"[うくぐすつぬぶむる]$"))]


def closing(text):
    """文末の札。「た」と「る」（言い切りの現在）だけを見る。"""
    core = re.sub(r"[。！？!?…―\s　]+$", "", text)
    return next((name for name, pattern in CLOSE if pattern.search(core)), None)


def rhythm(page):
    """場面全体の調子：文の長さ、続く文末、台詞の長さ。"""
    found, told = [], [s for s in page.sentences if s.kind == "tell" and len(s.text.strip("　 ")) > 1]
    sizes = [len(s.text.strip("　 ")) for s in told]
    if len(told) >= ENOUGH and sum(sizes) / len(sizes) < MEAN:
        found.append(make("choppy", told[0].start, told[0].text[:30], f"地の文の平均{sum(sizes) / len(sizes):.0f}字。40字以上の文は{sum(n >= 40 for n in sizes)}／{len(sizes)}"))
    for run in runs(told, [closing(s.text) if n <= PLAIN else None for s, n in zip(told, sizes)], SAME):
        found.append(make("same_ending", run[0].start, " ".join(s.text.strip("　 ") for s in run[:4]), f"{len(run)}文", end=run[-1].end))
    said = [len(p.text.strip("「」『』")) for p in page.pieces if p.kind == "say"]
    if len(said) >= TALKS and sum(n >= LONG for n in said) * 10 < len(said) and sum(n <= QUIP for n in said) * 20 >= len(said) * 7:
        at = next(p.start for p in page.pieces if p.kind == "say")
        found.append(make("clipped_talk", at, quote(page.body, at, 30), f"{len(said)}本のうち、{QUIP}字以下が{sum(n <= QUIP for n in said)}本、{LONG}字以上が{sum(n >= LONG for n in said)}本"))
    return found


def runs(rows, keys, need):
    """同じ札が need 個以上続く所。段落の切れ目はまたいでよい。"""
    start = 0
    for i in range(1, len(keys) + 1):
        if i == len(keys) or keys[i] is None or keys[i] != keys[start]:
            if keys[start] is not None and i - start >= need:
                yield rows[start:i]
            start = i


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
    single = ["短" if k == "tell" and sizes[i] <= 22 else None for i, k in enumerate(kinds)]
    for run in runs(list(range(len(kinds))), single, 4):
        found.append(make("one_line_paragraphs", page.paras[run[0]][0], " / ".join(body[slice(*page.paras[n])].strip()[:12] for n in run[:6]), f"{len(run)}段落"))
    brief = ["短" if s.kind == "tell" and len(s.text.strip("　 。")) <= BRIEF else None for s in page.sentences]
    for run in runs(page.sentences, brief, ROW):
        found.append(make("short_run", run[0].start, " ".join(s.text for s in run[:6]), f"{len(run)}文", end=run[-1].end))
    for a, b in zip(page.pieces, page.pieces[1:]):
        if a.kind == "say" and b.kind == "tell":
            s = next((s for s in page.sentences if s.start == b.start), None)
            if s and (TOLD.search(s.text) and FEELING.search(s.text) or re.match(rf"(?:と|それは|その)[^。]{{0,14}}(?:{FEELING.pattern})[^。]{{0,14}}(?:声|口調|言葉|響き)", s.text)):
                found.append(make("told_feeling", s.start, s.text[:60], end=s.end))
    last = [s for s in page.sentences if s.kind == "tell"][-1:]
    if last and MORAL.search(last[0].text) and page.sentences[-1] is last[0]:
        found.append(make("moral_close", last[0].start, last[0].text[:60], end=last[0].end))
    return found


BOX = re.compile(r"[(（]([^()（）\n]{2,16})[)）]")
WORDS = re.compile(r"[一-鿿々]|[0-9０-９]|[A-Za-zＡ-Ｚａ-ｚ]{3}|[ぁ-んァ-ヺ]{3}")      # 顔ではなく、言葉の入った括弧
FACE = re.compile(r"[ω∀∇▽Дд≧≦´｀`ﾟεз﹏◡ᴗツ◕ಠ╥]")
EYES = re.compile(r"([\^＾TＴ>＞<＜・･;；oOＯxXー－\-@＠=＝*＊?？°.．´｀])[_＿.．oＯOωーД∀\-―□△ ]+(?:\1|(?<=[>＞]_)[<＜]|(?<=[>＞]＿)[<＜])|^([・･ー－\-^＾])\2[;；]$|^[_＿]{2}$|^[TＴ]{2}$|[\^＾]・[\^＾]|^[\^＾]{2}$")
BARE = re.compile(r"[\^＾][_＿oＯ\-ー]?[\^＾][;；]?|(?<![A-Za-z])[TＴ][_＿][TＴ](?![A-Za-z])|[>＞][_＿.．][<＜]|;_;|；＿；|(?<![A-Za-z])(?:orz|OTL|ｏｒｚ)(?![A-Za-z])"
                  r"|(?<![A-Za-z0-9:;])[:;]-?[)(DP](?![A-Za-z0-9])|[\U0001F600-\U0001F64F\U0001F910-\U0001F92F\U0001F970-\U0001F97A☺☻☹]")


def faces(page):
    """顔文字と、顔の絵文字。台詞の中でも、作中のメールでも見る。"""
    spots = [(m.start(), m.end()) for m in BARE.finditer(page.body)]
    for m in BOX.finditer(page.body):
        inside = re.sub(r"[\s　]", "", m[1])
        if len(inside) > 1 and not WORDS.search(re.sub("[皿益]", "", inside)) and (len(inside) > 2 and FACE.search(inside) or EYES.search(inside)):
            spots.append(m.span())
    kept = [s for s in sorted(spots) if not any(o != s and o[0] <= s[0] and s[1] <= o[1] for o in spots)]
    return [make("kaomoji", a, quote(page.body, a, 16), end=b) for a, b in kept]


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
    return [*faces(page), *notation(page), *([*shape(page), *rhythm(page)] if KANA.search(page.body) else [])]

