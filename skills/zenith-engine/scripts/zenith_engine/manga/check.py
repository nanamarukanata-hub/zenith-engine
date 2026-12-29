"""ネームの検査。めくり、詰めこみ、絵と字の重なり、写し方の続き、場所、元の話との食い違い。

見るのは、機械で決められることだけ。絵になった時に面白いかは、見ていない。
"""
import re

from ..base import norm, require
from ..check import rating
from ..check.rules import RULES, make
from ..lang.speakers import Voice, attribute
from ..lang.text import Page
from . import page
from .book import VOICED, read, spread

BUBBLE, PANEL, SHEET, MANY = 40, 80, 200, 4       # フキダシ・コマ・頁の字数と、1コマのフキダシと人物の数の上限
MARKS = re.compile(r"[\s　、。，．！？!?…‥―ー〜「」『』（）・]+")
INNER = {"secret_word", "secret_reading", "secret_split", "speaker_unaware", "self_mismatch", "call_mismatch", "dead_person", "look_conflict"}


def plain(text):
    return MARKS.sub("", norm(text))


def pairs(text):
    text = plain(text)
    return {text[i:i + 2] for i in range(len(text) - 1)}


def solid(text):
    """意味を持つ字。漢字とカタカナ。活用や助詞の違いに引きずられずに、絵の説明と比べる。"""
    return set(re.findall(r"[一-龠々ァ-ヴ]", text))


def alike(line, said):
    """元の台詞が、ネームのどれかに残っているか。漫画では縮めるので、半分残っていれば同じと見る。"""
    want = pairs(line)
    return not want or any(plain(s) in plain(line) and len(plain(s)) >= 4 or len(want & pairs(s)) * 2 >= len(want) for s in said)


class Roster:
    """作品の外で、話者を当てるための名簿。"""

    def __init__(self, names):
        self.people = {n: {} for n in names}

    def names(self, who):
        return [who]


def turns(pages):
    """めくり。左の頁（奇数頁）の最後のコマの後で、めくる。"""
    answers, found = {}, []
    for n, row in enumerate(pages, 1):
        for k, p in enumerate(row, 1):
            if p["answer"]:
                answers.setdefault(plain(p["answer"]), []).append((n, k))
    last = len(pages)
    for n, row in enumerate(pages, 1):
        if n % 2 and n < last and not row[-1]["hook"]:
            found.append(("name_hook", n, len(row), "", ""))
        for k, p in enumerate(row, 1):
            if not p["hook"]:
                continue
            got = answers.get(plain(p["hook"]), [])
            # めくる前の問いは、同じ見開きに答えがあると、先に目に入る。右の頁の問いは、左の頁で答えてよい。
            early = next((a for a in got if (spread(a[0]) <= spread(n) if n % 2 else a[0] <= n)), None)
            if early:
                found.append(("name_spoiled", *early, p["hook"], f"{n}頁のヒキ"))
            elif not got and n < last:
                found.append(("name_unsolved", n, k, p["hook"], ""))
    return found


def crowded(pages):
    found = []
    for n, row in enumerate(pages, 1):
        if len(row) > 6:
            found.append(("name_crowded", n, 7, "", f"{len(row)}コマ。1頁は6コマまで"))
        for k, p in enumerate(row, 1):
            for s in p["says"]:
                if len(s["text"]) > BUBBLE:
                    found.append(("name_crowded", n, k, s["text"][:16], f"フキダシ1つに{len(s['text'])}字。{BUBBLE}字まで"))
            if len(p["who"]) > MANY:
                found.append(("name_crowded", n, k, "", f"人物が{len(p['who'])}人。{MANY}人まで。残りは show に「後ろに客たち」のように書く"))
            if len(p["says"]) > MANY:
                found.append(("name_crowded", n, k, "", f"フキダシが{len(p['says'])}つ。{MANY}つまで"))
            elif sum(len(s["text"]) for s in p["says"]) > PANEL:
                found.append(("name_crowded", n, k, "", f"1コマに{sum(len(s['text']) for s in p['says'])}字。{PANEL}字まで"))
        total = sum(len(s["text"]) for p in row for s in p["says"])
        if total > SHEET:
            found.append(("name_crowded", n, 1, "", f"1頁に{total}字。{SHEET}字まで"))
    return found


def pictures(pages):
    """絵と字の重なり、写し方の続き、場所、見せ場。"""
    found, run, past = [], [], None
    flat = [(n, k, p) for n, row in enumerate(pages, 1) for k, p in enumerate(row, 1)]
    for i, (n, k, p) in enumerate(flat):
        for s in p["says"]:
            mine = solid(s["text"])
            if s["how"] not in ("sound", "sign") and len(mine) >= 2 and len(plain(s["text"])) >= 6 and len(mine & solid(p["show"])) >= len(mine) * .8:
                found.append(("name_echo", n, k, s["text"], p["show"]))
        cut = p["who"][0]["cut"] if p["who"] else None
        run = [*run, cut] if run and cut and run[-1] == cut else [cut] if cut else []
        if len(run) == 3:
            found.append(("name_same_cut", n, k, "", ""))
        if p["place"] != past:
            past = p["place"]
            near = [q for _, _, q in flat[i:i + 2] if q["place"] == past]
            if past and not any(q["back"] and (not q["who"] or any(w["cut"] in ("full", "waist") for w in q["who"])) for q in near):
                found.append(("name_lost_place", n, k, past, ""))
    for s in range(spread(len(pages)) + 1):
        both = [(n, row) for n, row in enumerate(pages, 1) if spread(n) == s]
        rows = [p for _, row in both for p in row]
        if len(rows) >= 3 and not any(p["size"] == "big" for p in rows):
            found.append(("name_flat", both[0][0], 1, "", "と".join(f"{n}頁" for n, _ in both)))
    return found


def lines(pages, source, dropped, work=None, card=None):
    """元の話の台詞が残っているか。話した人が合っているか。"""
    said = [(n, k, s) for n, row in enumerate(pages, 1) for k, p in enumerate(row, 1) for s in p["says"]]
    body, texts, found = Page(source), [s["text"] for _, _, s in said], []
    for p in body.pieces:
        if p.kind == "say" and len(plain(p.text)) >= 4 and not alike(p.text, texts) and not alike(p.text, dropped):
            found.append(("name_lost_line", 0, 0, p.text, f"元の話の{body.line(p.start)}行目"))
    roll = work or Roster({s["who"] for _, _, s in said if s["who"]})
    cast = list(card["cast"]) if work else list(roll.people)
    owner = {n: who for who in cast for n in roll.names(who)}
    for v in attribute(body, roll, cast) if cast else ():
        if not v.sure or len(plain(v.piece.text)) < 4:
            continue
        for n, k, s in said:
            mine = pairs(s["text"])
            if s["who"] in owner and owner[s["who"]] != v.who and len(mine) >= 3 and len(mine & pairs(v.piece.text)) >= len(mine) * .8:
                found.append(("name_wrong_speaker", n, k, s["text"], f"元の話では{work.name(v.who) if work else v.who}"))
    return found


def canon(pages, work, card):
    """作品の中では、一人称・呼び方・秘密・知識・見た目を、小説と同じ規則で見る。"""
    from ..check import secrets, world
    from ..store.view import View
    view, found = View(work, card), []
    owner = {n: who for who in work.people for n in work.names(who)}
    for n, row in enumerate(pages, 1):
        for k, p in enumerate(row, 1):
            text, who = p["show"] + "\n", []
            for s in p["says"]:
                inner = s["text"].replace("「", "『").replace("」", "』")
                text += f"「{inner}」\n" if s["how"] in VOICED and s["how"] != "heart" else f"（{inner}）\n" if s["how"] == "heart" else inner + "\n"
                who += [owner.get(s["who"])] if s["how"] in VOICED and s["how"] != "heart" else []
            body = Page(text)
            voices = [Voice(piece, w, w is not None) for piece, w in zip((q for q in body.pieces if q.kind == "say"), who)]
            for f in [*secrets.check(body, view, voices), *world.check(body, view, voices)]:
                if f["rule"] in INNER:
                    found.append((f["rule"], n, k, f["quote"], f["detail"]))
    return found


def report(doc, source="", work=None, card=None):
    """→ (指摘, 割り付け)。割り付けは、コマに入りきらない頁があれば None。"""
    pages = read(doc)
    dropped = doc.get("dropped", [])
    require(isinstance(dropped, list) and all(isinstance(d, str) for d in dropped), "dropped は、削った台詞の配列")
    rows = [*turns(pages), *crowded(pages), *pictures(pages)]
    rows += lines(pages, source, dropped, work, card) if source else []
    rows += canon(pages, work, card) if work else []
    laid = page.lay(pages)
    full = {n for rule, n, *_ in rows if rule == "name_crowded"}
    for n, done in enumerate(laid, 1):
        if isinstance(done, dict) and n not in full:
            rows += [("name_tight", n, i + 1, pages[n - 1][i]["show"], "") for i in done["tight"]]
    out = []
    for rule, n, k, quote, detail in rows:
        out.append(dict(make(rule, None, quote, detail), page=n, panel=k, where=f"{n}頁{k}コマ" if n else "全体"))
    if work:
        cast = {who for who in work.people for p in (c for row in pages for c in row) for w in p["who"] if w["name"] in work.names(who)} | set(card["cast"])
        body = "\n".join(x for row in pages for p in row for x in (p["show"], *(s["text"] for s in p["says"])))
        out += [dict(f, page=0, panel=0, where="全体") for f in rating.check(work, body, sorted(cast))]
    order = {"error": 0, "warn": 1, "note": 2}
    out.sort(key=lambda f: (order[f["severity"]], f["page"], f["panel"], list(RULES).index(f["rule"])))
    return out, None if any(isinstance(d, dict) for d in laid) else laid
