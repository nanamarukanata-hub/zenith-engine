"""人間の読者に渡す投票用紙。用紙には稿の出どころを書かず、鍵は別のファイルに置く。"""
import json
from math import comb
from pathlib import Path
import secrets

from ..base import ZenithError, parse_json, read_text, require, save, write_text

PAPER, KEY = "読みくらべ.html", "鍵.json"


def make(folder, pairs, title="読みくらべ"):
    """pairs は [(甲のファイル, 乙のファイル)]。先に出す稿は、読む人のブラウザがくじで決める。"""
    folder = Path(folder)
    require(pairs, "比べる稿を、2つずつ渡す")
    require(not (folder / KEY).exists(), f"{folder / KEY} がもうある。集めた票が読めなくなるので、別のフォルダにする")
    codes = iter(sorted({secrets.token_hex(3) for _ in range(len(pairs) * 4)}))
    ballot, sheet, key = secrets.token_hex(4), [], {}
    for n, files in enumerate(pairs, 1):
        drafts = [dict(code=next(codes), text=read_text(f).strip("\n")) for f in files]
        require(drafts[0]["text"] != drafts[1]["text"], f"{n}組目の2つが、同じ文章")
        key[str(n)] = {d["code"]: dict(side=side, file=str(f)) for d, side, f in zip(drafts, "ab", files)}
        sheet.append(dict(id=str(n), drafts=sorted(drafts, key=lambda d: d["code"])))
    data = dict(ballot=ballot, title=title, pairs=sheet, chars=round(sum(len(d["text"]) for p in sheet for d in p["drafts"]), -2))
    page = read_text(Path(__file__).with_name("ballot.html"))
    safe = title.replace("&", "&amp;").replace("<", "&lt;")
    write_text(folder / PAPER, page.replace("__TITLE__", safe).replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")))
    save(folder / KEY, dict(ballot=ballot, pairs=key))
    return dict(paper=str(folder / PAPER), key=str(folder / KEY), pairs=len(sheet), chars=data["chars"], next=f"{PAPER} だけを読む人に渡す。{KEY} は渡さない")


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
    seen, left, rows, notes, first, quick = set(), [], {p: dict(a=0, b=0, same=0) for p in key["pairs"]}, [], [0, 0], 0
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
            codes = key["pairs"].get(str(v.get("pair")), {})
            if v.get("known"):
                left.append(f"{n}行：{v['pair']}組目は、前に読んだことがある")
            elif v.get("pick") == "same":
                rows[str(v["pair"])]["same"] += 1
            elif v.get("pick") in codes:
                rows[str(v["pair"])][codes[v["pick"]]["side"]] += 1
                first = [first[0] + (v["pick"] == v.get("first")), first[1] + 1]
                quick += min(v.get("seconds") or [0]) < 20
                if v.get("note"):
                    notes.append(dict(pair=v["pair"], side=codes[v["pick"]]["side"], note=str(v["note"])[:400]))
    a, b = sum(r["a"] for r in rows.values()), sum(r["b"] for r in rows.values())
    p = chance(a, b)
    return dict(readers=len(seen), a=a, b=b, same=sum(r["same"] for r in rows.values()), chance=p,
                reading="票が無い" if p is None else "差があると言ってよい" if p < 0.05 else "この票数では、差があるとは言えない",
                pairs=[dict(pair=k, a_file=next(c["file"] for c in key["pairs"][k].values() if c["side"] == "a"), b_file=next(c["file"] for c in key["pairs"][k].values() if c["side"] == "b"), **r) for k, r in rows.items()],
                first_shown=round(first[0] / first[1], 2) if first[1] else None, quick=quick, notes=notes, left=left)
