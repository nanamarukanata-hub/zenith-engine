"""赤入れの学習。AI の稿と作者の確定稿の差から、直しの癖を規則の候補にする。

候補は提案に置くだけで、作者が採用するまで効かない。直した文の実物は、書く役に渡さない（文体と長さが引きずられる）。
"""
from collections import Counter
from difflib import SequenceMatcher
import re

from ..base import norm, read_text, save
from ..check import style
from ..lang.text import Page
from ..store.commit import drafts
from .flow import accepted

EDGE = re.compile(r"^[ぁ-ん]{0,2}$|^[のにをはがもでとへやて、。]|[、。「」]")


def pairs(work):
    """作者が手を入れて確定した場面の、直す前と後。"""
    for key in accepted(work):
        target, past = work.root / "accepted" / f"{key}.txt", drafts(work, key)
        if past and target.is_file():
            before, after = read_text(past[-1]), read_text(target)
            if norm(before) != norm(after):
                yield key, before, after


def cut(before, after):
    """消された部分の文字列。3字までの一致は、偶然とみなしてつなぐ。"""
    out, at = [], 0
    for m in SequenceMatcher(None, before, after, autojunk=False).get_matching_blocks():
        if m.size >= 4 or m.a == len(before):
            if m.a - at >= 2:
                out.append(before[at:m.a])
            at = m.a + m.size
    return out


def phrases(rows, least):
    """別々の場面で、くり返し消された言い回し。長いものを優先し、含まれる短いものは捨てる。"""
    seen, kept = Counter(), Counter()
    for _, before, after in rows:
        grams = {part[i:i + n] for part in cut(before, after) for n in range(3, 9) for i in range(len(part) - n + 1)}
        grams = {g for g in grams if not EDGE.search(g) and re.search(r"[一-龠ァ-ヶ]", g)}
        seen.update(g for g in grams if before.count(g) > after.count(g))
        kept.update(g for g in grams if g in after)
    good = [g for g, n in seen.items() if n >= least and kept[g] == 0]
    good.sort(key=lambda g: (-seen[g], -len(g)))
    out = []
    for g in good:
        if not any(g in o or o in g for o, _ in out):
            out.append((g, seen[g]))
    return out[:12]


def habits(rows, least):
    """機械で数えられる癖のうち、作者が場面ごとに減らしているもの。"""
    fell, titles = Counter(), {}
    for _, before, after in rows:
        a, b = (Counter(f["rule"] for f in style.check(Page(t)) if f["severity"] != "note") for t in (before, after))
        titles.update({f["rule"]: (f["title"], f["fix"]) for f in style.check(Page(before))})
        fell.update(r for r in a if b[r] < a[r])
    return [(r, n, *titles[r]) for r, n in fell.most_common() if n >= least]


def shape(rows, least):
    """長さと閉じ方の癖。"""
    out = []
    last = sum(bool(cut(b.rstrip()[-60:], a.rstrip()[-60:])) and b.rstrip()[-20:] != a.rstrip()[-20:] and len(a) < len(b) for _, b, a in rows)
    if last >= least and last / len(rows) >= 0.6:
        out.append(("ending", last, "場面の終わりを、1つ手前の動作で切る。"))
    size = [len(a.strip()) / max(1, len(b.strip())) for _, b, a in rows]
    middle = sorted(size)[len(size) // 2]
    if len(rows) >= least and middle < 0.88:
        out.append(("shorter", len(rows), f"いまの書き方より、{round((1 - middle) * 100)}%ほど短くする。説明を先に削る。"))
    return out


def study(work, least=2):
    rows = list(pairs(work))
    taken = {w for r in work.rules for w in r.get("ban", [])} | {r["id"] for r in work.rules}
    rules = [dict(id=f"cut-{i}", say=f"「{g}」を使わない。", ban=[g], why=f"{len(rows)}場面のうち{n}場面で消された", **{"from": "learn"})
             for i, (g, n) in enumerate(phrases(rows, least), len(work.rules) + 1) if g not in taken]
    rules += [dict(id=f"habit-{r.replace('_', '-')}", say=f"{title}のを避ける。{fix}", why=f"{n}場面で直された", **{"from": "learn"}) for r, n, title, fix in habits(rows, least)
              if f"habit-{r.replace('_', '-')}" not in taken]
    rules += [dict(id=f"shape-{k}", say=say, why=f"{n}場面で直された", **{"from": "learn"}) for k, n, say in shape(rows, least) if f"shape-{k}" not in taken]
    if not rules:
        return dict(scenes=len(rows), rules=[], hint=f"規則にできるほど同じ直しが無い（{least}場面以上でそろうと候補になる）")
    path = work.root / "plan/proposals/learn.json"
    save(path, {"rules": rules, "note": "赤入れから見つけた候補。要らない行を消してから採用する"})
    return dict(scenes=len(rows), rules=[f"{r['say']}（{r['why']}）" for r in rules], next=f"zenith adopt {path.relative_to(work.root).as_posix()}")
