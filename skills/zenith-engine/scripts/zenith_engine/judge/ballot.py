"""人間の読者に渡す投票用紙。2〜4稿を、続きを読みたい順に並べてもらう。用紙には稿の出どころを書かず、鍵は別のファイルに置く。"""
from itertools import combinations
import json
from math import comb
from pathlib import Path
import secrets

from ..base import ZenithError, parse_json, read_text, require, save, write_text

PAPER, KEY = "読みくらべ.html", "鍵.json"


def arms(files):
    """組の中での稿の呼び名。「場面.書き方.txt」の形なら書き方、そうでなければ a・b・c・d。"""
    names = [Path(f).stem.split(".")[-1] if "." in Path(f).stem else "" for f in files]
    return names if all(names) and len(set(names)) == len(names) else list("abcd")[:len(files)]


def make(folder, sets, title="読みくらべ", note=""):
    """sets は、同じ場面を書いた2〜4つのファイルの並び。見せる順は、読む人のブラウザがくじで決める。note は、始めの頁に足す一言。"""
    folder = Path(folder)
    require(sets, "比べる稿を渡す")
    require(all(2 <= len(files) <= 4 for files in sets), "1組は2〜4つ")
    require(not (folder / KEY).exists(), f"{folder / KEY} がもうある。集めた票が読めなくなるので、別のフォルダにする")
    codes = iter(sorted({secrets.token_hex(3) for _ in range(sum(map(len, sets)) * 4)}, key=lambda _: secrets.token_bytes(4)))
    ballot, sheet, key = secrets.token_hex(4), [], {}
    for n, files in enumerate(sets, 1):
        drafts = [dict(code=next(codes), text=read_text(f).strip("\n")) for f in files]
        require(len({d["text"] for d in drafts}) == len(drafts), f"{n}組目に、同じ文章がある")
        key[str(n)] = {d["code"]: dict(arm=arm, file=str(f)) for d, arm, f in zip(drafts, arms(files), files)}
        sheet.append(dict(id=str(n), drafts=sorted(drafts, key=lambda d: d["code"])))
    data = dict(ballot=ballot, title=title, note=note, sets=sheet, chars=round(sum(len(d["text"]) for p in sheet for d in p["drafts"]), -2))
    page = read_text(Path(__file__).with_name("ballot.html"))
    safe = title.replace("&", "&amp;").replace("<", "&lt;")
    write_text(folder / PAPER, page.replace("__TITLE__", safe).replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")))
    save(folder / KEY, dict(ballot=ballot, sets=key))
    return dict(paper=str(folder / PAPER), key=str(folder / KEY), sets=len(sheet), chars=data["chars"], next=f"{PAPER} だけを読む人に渡す。{KEY} は渡さない")


def chance(a, b):
    """本当は差が無い時に、これ以上かたよる確率（両側の二項検定）。"""
    n = a + b
    if not n:
        return None
    odds = [comb(n, k) for k in range(n + 1)]
    return round(sum(x for x in odds if x <= odds[a]) / 2**n, 3)


def count(folder, files):
    """集めた答えを数える。前に読んだ組、同じ人の2回目は除く。"""
    key = parse_json(read_text(Path(folder) / KEY))
    lines = [x.strip() for f in files for x in read_text(f).splitlines() if x.strip()]
    require(lines, "答えが無い")
    seen, left, votes, first, quick = set(), [], {k: [] for k in key["sets"]}, [0, 0], 0
    for n, line in enumerate(lines, 1):
        try:
            doc = parse_json(line)
        except ZenithError:
            doc = None
        if not isinstance(doc, dict) or doc.get("ballot") != key["ballot"] or not isinstance(doc.get("votes"), list):
            left.append(f"{n}行：この用紙の答えではない")
            continue
        if doc.get("voter") in seen:
            left.append(f"{n}行：同じ人の2回目")
            continue
        seen.add(doc.get("voter"))
        for v in doc["votes"]:
            codes, rank = key["sets"].get(str(v.get("set")), {}), v.get("rank")
            if v.get("known"):
                left.append(f"{n}行：{v['set']}組目は、前に読んだことがある")
            elif not codes or not isinstance(rank, dict) or set(rank) != set(codes) or not all(type(r) is int and 1 <= r <= len(codes) for r in rank.values()):
                left.append(f"{n}行：{v.get('set')}組目の順位が読めない")
            else:
                votes[str(v["set"])].append(dict(rank={codes[c]["arm"]: r for c, r in rank.items()}, note=str(v.get("note") or "")[:400]))
                tops = [c for c in rank if rank[c] == min(rank.values())]
                if len(tops) == 1:
                    first = [first[0] + (tops[0] == v.get("first")), first[1] + 1]
                quick += min(v.get("seconds") or [0]) < 20
    versus = {}
    for rows in votes.values():
        for row in rows:
            for x, y in combinations(row["rank"], 2):
                x, y = sorted((x, y))
                d = versus.setdefault((x, y), [0, 0, 0])
                d[0 if row["rank"][x] < row["rank"][y] else 1 if row["rank"][x] > row["rank"][y] else 2] += 1
    out = []
    for (x, y), (a, b, same) in sorted(versus.items()):
        p = chance(a, b)
        out.append(dict(a=x, b=y, a_wins=a, b_wins=b, same=same, chance=p,
                        reading="どちらも同じ" if p is None else "差があると言ってよい" if p < 0.05 else "この票数では、差があるとは言えない"))
    return dict(readers=len(seen), versus=out, sets=[dict(set=k, files={c["arm"]: c["file"] for c in key["sets"][k].values()}, votes=rows) for k, rows in votes.items()],
                first_shown=round(first[0] / first[1], 2) if first[1] else None, quick=quick, left=left)
