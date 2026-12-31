"""続けて読むと「またか」と思う所。直前の返事を見て、次の返事で使わない言い方を決める。

長いなりきりは、同じしぐさ、同じ決め台詞、同じ終わり方へ寄っていく。寄り始めた所で、書く役へ知らせる。
"""
from collections import Counter
import re

from ..check import habit
from ..check.rules import make
from ..lang.text import Page

LATELY = 10                 # 見比べる、直前の返事の数
SHORT, LONG = 4, 8          # 台詞の中の言い回し。短い物は3回、長い物は2回で使い古し
CUT = re.compile(r"[、。！？!?…―「」『』（）\s　]+")
TOPIC = re.compile(r"[はがも]$|^と.*[言云い][っう][たう]?$|(?:さん|ちゃん|くん|様|先生)$")      # 主語だけ、呼びかけだけのまとまり
SOLID = re.compile(r"[一-龠々ァ-ヶ]")


def clauses(page, kind="say", least=1):
    """句読点に挟まれたまとまり。least は、入っていてほしい漢字とカタカナの数。

    出てきた順に並べる。同じ数の物から選ぶ時に、票を作る時と返事を確かめる時とで、選ぶ物が変わらないように。
    """
    return dict.fromkeys(c for p in page.pieces if p.kind == kind for c in CUT.split(p.text) if len(c) >= SHORT and len(SOLID.findall(c)) >= least)


def names(session):
    return habit.terms(session.work)


def usual(session):
    """話し方として決めてある言葉。くり返してよい。"""
    people = session.work.people
    return " ".join(str(people[w].get(k, "")) for w in session.cast for k in ("voice", "note"))


def rows(session):
    return [t["reply"] for t in session.turns()[-LATELY:]]


def worn(session):
    """→ {種類: [言い方]}。次の返事で避ける物。"""
    replies = rows(session)
    if len(replies) < 2:
        return {}
    pages, skip = [Page(r) for r in replies], usual(session)
    known, fixed = names(session), habit.settled(session.work)
    traces = [habit.trace(p, str(n), known) for n, p in enumerate(pages)]
    called = {w for who in session.all for p in session.work.people.values() if (w := p.get("calls", {}).get(who))}
    said = Counter(c for p in pages for c in clauses(p))
    out = {"台詞": [c for c, n in said.most_common() if n >= (2 if len(c) >= LONG else 3) and not TOPIC.search(c) and c not in skip and c not in called],
           "地の文": [k for k, _ in habit.repeated(traces)]}
    told = Counter(c for p in pages for c in clauses(p, "tell", 2))
    mine = [w for w in known if len(w) > 1]
    out["地の文"] += [c for c, n in told.most_common() if n >= 3 and not TOPIC.search(c) and not any(c in k for k in out["地の文"]) and not any(c.startswith(w) for w in mine)]
    seen = Counter(k for t in traces for k in t.gestures if k not in fixed)
    out["しぐさ"] = [next(t.gestures[k][1] for t in reversed(traces) if k in t.gestures) for k, n in seen.most_common() if n >= 3 + (k in habit.USUAL)]
    out["たとえ"] = list(dict.fromkeys("・".join(k) for t in traces[-5:] for k in t.similes))
    for what, kinds, title in (("closes", (*habit.ENDS, "台詞"), "終わり方"), ("opens", (*habit.STARTS, "説明", "動き"), "始まり方")):
        last = [getattr(t, what) for t in traces[-4:]]
        if len(last) == 4 and len(set(last)) == 1 and last[0] in kinds:
            out[title] = [f"4回続けて「{last[0]}」"]
    return {k: v[:6] for k, v in out.items() if v}


def advice(session):
    return [f"{k}：{'、'.join(v)}" for k, v in worn(session).items()]


def check(session, reply):
    """返事が、使い古した言い方をまた使っている所。"""
    found, page = [], Page(reply)
    now, old = habit.trace(page, "", names(session)), worn(session)
    said = clauses(page)
    for c in old.get("台詞", []):
        if c in said:
            found.append((reply.find(c), c, "この台詞は、続けて出ている"))
    plain, at = habit.flat(reply, ())       # 句読点の位置だけが違う物も、同じ言い回しと見る
    for c in old.get("地の文", []):
        n = plain.find(c)
        if n >= 0:
            found.append((at[n], reply[at[n]:at[n + len(c) - 1] + 1], "この言い回しは、続けて出ている"))
    parts = {q: k for k, (_, q) in now.gestures.items()}
    for g in old.get("しぐさ", []):
        m = habit.GESTURE.search(g)
        hit = next((q for q, k in parts.items() if m and k == (m["part"], m["verb"])), None)
        if hit:
            found.append((reply.find(hit), hit, "このしぐさは、続けて出ている"))
    for key, (at, quote) in now.similes.items():
        if "・".join(key) in old.get("たとえ", []):
            found.append((at, quote, "同じ物に、またたとえている"))
    return [make("rp_worn", at, quote[:40], why, end=at + len(quote)) for at, quote, why in sorted(found)
            if not any(at > a and at + len(quote) <= a + len(q) for a, q, _ in found)]
