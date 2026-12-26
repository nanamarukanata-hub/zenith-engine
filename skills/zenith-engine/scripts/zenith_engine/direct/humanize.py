"""AIらしい型が並んだ稿を、出来事と台詞を変えずに直す。

直すのは AI か人で、ここがするのは、作業票を作ることと、返った直しを1つずつ確かめることだけ。
台詞、人の名、数、時、終わり方が変わった直しは捨てる。良い稿を痩せさせるのが、いちばんの失敗なので。
"""
from collections import Counter
import copy
import re

from ..base import ZenithError, require, section
from ..check import patch as patches, style
from ..lang.kana import numbers
from ..lang.speakers import selves
from ..lang.text import Page
from .tickets import FENCE, lines, numbered

SHARE, SMALL, WHOLE = .3, 30, .1     # 1か所で減らしてよい長さ（割合か、字数の大きいほう）と、全体で変えてよい割合
GROW, MORE = .1, 12                  # 1か所で増やしてよい長さ。つなぎの言葉の分だけ
WORD = r"[一-龠々]{1,4}|[ァ-ヴー]{2,8}"
TITLED = re.compile(rf"({WORD})(?=さん|君|くん|ちゃん|様|氏|先生|さま|殿)")
ACTOR = re.compile(rf"(?:^|(?<=[。、」\n　]))({WORD})(?=[はがも][^。「」\n]{{0,24}}(?:言|云|答え|尋ね|訊|聞|呼|叫|囁|笑|頷|うなず|振り|立っ|座|歩|走|黙|見[たてるつ]|開け|閉め|取っ|出し|置い|指し))")
COMMON = set("私 俺 僕 彼 彼女 自分 誰 何 人 男 女 老人 少年 少女 子供 二人 三人 皆 声 目 手 足 風 音 窓 戸 扉 雨 波 火 水 灯 影 今 次 前 後 上 下 中 外 全員 相手 沈黙 静寂 空気 時間 言葉".split())
KATA = re.compile(r"[ァ-ヴー]{3,}")
WHEN = re.compile(r"[月火水木金土日]曜|一昨日|昨日|昨夜|昨晩|今日|今朝|今夜|今晩|明日|明後日|翌日|翌朝|先週|来週|先月|来月|去年|昨年|今年|来年|正午|真夜中|深夜|明け方|夜明け|夕方|朝|昼|夜|春|夏|秋|冬")
BARE = re.compile(r"[〇一二三四五六七八九十百千]{2,}|[0-9０-９]+|[一二三四五六七八九](?=[歩段匹頭軒皿冊曲発拍行列組袋缶滴輪筋])")
ENOUGH = re.compile(r"十分(?=[だにな])")      # 「十分だった」は、10分ではない
DENY = re.compile(r"な(?:い|かっ|く|けれ)|(?<=[らかがさたなばまわしきちびみりえけせてねべめれ])(?:ず|ぬ)(?=[、。に])|ません")
TURN = re.compile(r"(?:では|じゃ|でも|だけで)な(?:い|く|かっ)")
FREE = ("tell", "stage")            # 台本で、文章を直してよい行


def people(body, keep=(), game=False):
    """本文に出る人の名。呼び名の付く語、人の動作の主として2回以上出る語、台本の話者。keep は、必ず守る語。"""
    from ..script.zs import actor, everything
    found = {actor(r) for _, r in everything(script_of(body)) if r["k"] == "say"} if game else set()
    found |= {m[1] for m in TITLED.finditer(body)} | {m[1] for m in ACTOR.finditer(body) if body.count(m[1]) > 1}
    return {w for w in found - COMMON if w} | {w for w in keep if w in body}


def script_of(body):
    from ..script.zs import parse
    return parse(body)


def frame(body):
    """台本のうち、変えてはいけない所だけの形。"""
    from ..script.zs import bare, everything
    script = copy.deepcopy(script_of(body))
    for _, row in everything(script):
        if row["k"] in FREE:
            row["text"] = "（）" if row["text"].startswith(("（", "(")) else "□"
    return bare(script)


def spoken(page):
    return [p.text for p in page.pieces if p.kind != "tell"]


def told(text):
    """数と時を拾う文章。台詞は、別に1字ずつ比べる。"""
    return "\n".join(p.text for p in Page(text).pieces if p.kind == "tell")


def counts(text):
    """数。単位の付く物と、「木箱が十二、」のように裸で出る物。"""
    text = ENOUGH.sub("足り", text)
    found = numbers(text)
    bare = [m[0] for m in BARE.finditer(text) if not any(a < m.end() and m.start() < b for *_, a, b in found)]
    return Counter([(n, unit) for n, unit, *_ in found] + [(w,) for w in bare])


def length(text):
    return sum(1 for c in text if not c.isspace())


def differ(old, new):
    """2つの集まりの違いを、読める形で。"""
    show = lambda rows: "・".join(sorted("".join(str(x) for x in r if x is not None) if isinstance(r, tuple) else r for r in rows))  # noqa: E731
    gone, come = old - new, new - old
    return "／".join([*(["消えた：" + show(gone)] if gone else []), *(["増えた：" + show(come)] if come else [])])


def summed(text):
    """終わりの総括を除いた文章。「今夜は十分だった。」の今夜は、時の情報に数えない。"""
    rows = [s.text for s in Page(text).sentences]
    return "\n".join(rows[:-1] if rows and style.MORAL.search(rows[-1]) else rows)


def ending(old, new):
    """最後の一文が前と同じか、終わりの総括を2文まで消しただけか。"""
    a, b = [s.text for s in Page(old).sentences], [s.text for s in Page(new).sentences]
    return bool(b) and any(b[-1] == x for x in a[-3:])


def guard(body, after, old, new, names, game=False):
    """直しが壊した物。body・after は全文、old・new は直した所だけ。無ければ空。"""
    bad = []
    if game:
        try:
            if frame(body) != frame(after):
                bad.append("台詞、選択肢、番号、記法のどれかが変わった")
        except ZenithError as error:
            return [f"台本として読めない：{error}"]
    elif spoken(Page(body)) != spoken(Page(after)):
        bad.append("台詞か心の声が変わった")
    here, there = {w for w in names if w in old}, {w for w in names if w in new}
    strange = {m[0] for m in KATA.finditer(new) if m[0] not in body} | ({m[1] for m in TITLED.finditer(new) if m[1] not in body} - COMMON)
    if here != there or strange:
        bad.append("名前か新しい語：" + differ(here, there | strange))
    a, b = (old, new) if game else (told(old), told(new))
    if counts(a) != counts(b):
        bad.append("数：" + differ(counts(a), counts(b)))
    if not game and body.rstrip().endswith(old.rstrip()):
        a, b = summed(a), summed(b)
    if Counter(WHEN.findall(a)) != Counter(WHEN.findall(b)):
        bad.append("時：" + differ(Counter(WHEN.findall(a)), Counter(WHEN.findall(b))))
    if {w for w, *_ in selves(b)} - {w for w, *_ in selves(body)}:
        bad.append("一人称が変わった")
    if length(new) - length(old) > max(MORE, length(old) * GROW):
        bad.append(f"書き足している（{length(old)}字→{length(new)}字）")
    if length(old) - length(new) > max(SMALL, length(old) * SHARE):
        bad.append(f"長さが変わりすぎ（{length(old)}字→{length(new)}字）")
    if not game and not ending(body, after):
        bad.append("終わり方が変わった")
    return bad


def alarms(body, game, work=None, card=None):
    """警告と誤りの数。直した後に増えていれば、新しい型を持ち込んでいる。"""
    if work:
        from ..check import inspect
        return Counter(f["rule"] for f in inspect(work, card, body)["findings"] if f["severity"] != "note")
    return Counter() if game else Counter(f["rule"] for f in style.check(Page(body)))


def span(page, row, last):
    """直す段落の範囲。line から to まで。"""
    line, to = row.get("line"), row.get("to", row.get("line"))
    require(isinstance(line, int) and isinstance(to, int) and isinstance(row.get("text"), str), "直しは {\"line\": 行番号, \"to\": 行番号（1段落なら省く）, \"text\": \"直した文章\"} の形")
    rows = {page.line(a): (a, b) for a, b in page.paras}
    require(line in rows and to in rows and line <= to, f"{line}〜{to}行目は、段落の始まりではない")
    require(to < last, f"{line}〜{to}行目が、ほかの直しと重なっている")
    return line, to, rows[line][0], rows[to][1]


def apply(body, doc, game=False, keep=(), work=None, card=None):
    """直しを、下から1つずつ当てる。→ (直した本文, 当てた直し, 捨てた直し)"""
    require(isinstance(doc, dict) and isinstance(doc.get("patches"), list) and all(isinstance(r, dict) for r in doc["patches"]), "直しは {\"patches\": […]} の形。直す所が無ければ空の一覧")
    names, first, done, refused, last = people(body, keep, game), body, [], [], float("inf")
    was = alarms(body, game, work, card)
    for row in sorted(doc["patches"], key=lambda r: -r["line"] if isinstance(r.get("line"), int) else 0):
        try:
            line, to, a, b = span(Page(body), row, last)
        except ZenithError as error:
            refused.append(dict(line=row.get("line"), why=[str(error)]))
            continue
        old, new = body[a:b], row["text"].strip("\n")
        if game and "\n" not in old and "\n" not in new and new:
            new = patches.same_place(old, new)
        # 段落ごと消す時は、残った空行も詰める。
        after = body[:a] + new + body[b:] if new.strip() else (body[:a].rstrip("\n") + body[b:] if a else body[b:].lstrip("\n"))
        bad, now = guard(body, after, old, new, names, game) if new != old else ["前と同じ"], was
        if not bad:
            try:
                now = alarms(after, game, work, card)
                bad = [f"新しい指摘が増えた：{style.make(r)['title']}" for r in sorted(now - was)]
                bad += [f"正本に無い語：{w}" for w in (patches.novelty(work, body, new) if work else [])]
            except ZenithError as error:
                bad = [str(error)]
        if not bad and abs(length(after) - length(first)) > max(SMALL, length(first) * WHOLE):
            bad = [f"全体の長さが変わりすぎ（{length(first)}字→{length(after)}字）。直す所を絞る"]
        shown = dict(line=line, **({"to": to} if to != line else {}), **({"型": row["type"]} if row.get("type") else {}))
        if bad:
            refused.append(dict(shown, why=bad))
            continue
        less = len(DENY.findall(TURN.sub("", old))) != len(DENY.findall(TURN.sub("", new)))
        done.append(dict(shown, 前=old.strip(), 後=new.strip() or "（消した）", **({"読み直す": "打ち消しの数が変わった。意味が逆になっていないか"} if less else {})))
        body, was, last = after, now, line
    return body, done[::-1], refused[::-1]


def ticket(body, game=False, like="", title=""):
    """直す役への作業票。これ1枚で足りる。"""
    page = Page(body)
    found = [] if game else [f for f in style.check(page) if f["at"] is not None and f["rule"] in style.TASTE]
    out = [f"# 人が書いた文章に戻す{'：' + title if title else ''}", "",
           f"あなたは、この稿の文章だけを直す編集者です。話、台詞、書いた人の声は変えません。{FENCE}",
           "", "## 守る物。破った直しは、機械が捨てる", "", section("humanize", "守る物"),
           f"- 減らしてよいのは、1か所で3割（短い段落は{SMALL}字）まで、全体で1割まで。書き足しは、つなぎの言葉だけ。",
           "", "## 直し方", "", section("humanize", "直し方"), "", "## 直す型", "", section("humanize", "直す型"), "", "## 直さない物", "", section("humanize", "直さない物")]
    if game:
        out += ["", "## 台本で直してよい行", "", "地の文と、（　）の演出だけ。記法、字下げ、行の終わりの # で始まる番号は、そのまま残す。"]
    out += lines("機械が見つけた所。残す時に当たるなら、直さない", [f"{page.line(f['at'])}行目：{f['title']}（{f['quote']}）" for f in found])
    if like.strip():
        out += ["", "## 書いた人の見本。調子だけを合わせ、中身と言い回しは持ち込まない", "", "<見本>", like.strip()[:1500], "</見本>"]
    out += ["", "## 本文（数字は行番号）", "", numbered(page), "", "## 出力", "",
            "次の形の JSON だけを返す。text は、line の段落の全文。続く段落をまとめる時だけ、終わりの段落を to に書く。段落を消すなら text を空にする。直す所が無ければ patches を空にする。",
            '{"patches": [{"line": 12, "to": 14, "type": "短い文が3つ以上続く", "text": "…"}]}']
    return "\n".join(out) + "\n"
