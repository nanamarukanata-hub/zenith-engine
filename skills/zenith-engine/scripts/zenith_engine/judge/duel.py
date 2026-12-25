"""伏せた2〜4稿の比較。並べる順を変えて2度見せ、項目ごとの点から順位を決める。

別々に採点させるより、同時に見せるほうが人の好みに近い。点は、本文にある引用で支えられた所だけを数える。
判定役の癖（先に出たほうを選ぶ）は並べ替えで、当てになるかは傷を付けた稿との検定と、人の順位との一致で測る。
"""
from collections import Counter
import hashlib
from itertools import combinations
import json
import re

from ..base import read_text, require, save, write_text
from ..direct import tickets
from ..direct.extract import document

SIDES, NAMES = "abcd", "XYZW"
LINE, FLOOR = 3, 2     # 傷を挙げた項目の上限／引用で支えられていない点の上限


def brief(work, card):
    """判定する人へ渡す依頼。設定の全部ではなく、約束だけを書く。"""
    from ..check.gap import planned
    from ..store.view import View
    view = View(work, card, planned(work, card["at"]))
    low, high = card.get("length", work.config.get("length", [1, 10**6]))
    out = [f"作品：{work.config['title']}　{work.config.get('style', '')}",
           "人物：" + "／".join(f"{work.name(w)}（{work.people[w].get('role', '')}。{work.people[w].get('voice', '')}）" for w in card["cast"]),
           f"視点：{work.name(card['pov'])}", f"狙い：{card['goal']}", f"変わること：{card.get('turn', '—')}",
           "起きること：" + "　→　".join(f"{work.name(b['who'])}が{b['do']}" for b in card["beats"]), f"終点：{card['stop']}", f"分量：{low}〜{high}字"]
    barred = view.barred()
    if barred:
        out.append("この場面で明かしてはいけないこと：" + "／".join(work.facts[k]["text"] for k in barred))
    return "\n".join(out)


def is_script(texts):
    return all(re.search(r"^== \S", t, re.M) for t in texts)


def sheets(ask, *drafts):
    """並べる順を変えた2枚の票。順は、中身から決まる（毎回同じになり、偏りも出ない）。2枚目は、1枚目の逆。"""
    require(2 <= len(drafts) <= len(SIDES), f"比べる稿は、2〜{len(SIDES)}つ")
    text = dict(zip(SIDES, drafts))
    first = sorted(text, key=lambda s: hashlib.sha256(("\0".join(drafts) + "\0" + s).encode()).hexdigest())
    game = is_script(drafts)
    return [dict(order=o, prompt=tickets.judge(ask, {NAMES[n]: text[s].strip("\n") for n, s in enumerate(o)}, game)) for o in (first, first[::-1])]


def read(raw, order, texts):
    """判定を、稿の名前に直して点を数える。本文に無い引用の点は認めず、傷を挙げた項目は出版の最低線を超えない。"""
    from ..check.secrets import plain
    doc, out, game = document(raw), {}, is_script(texts.values())
    require(isinstance(doc, dict), "判定が、稿ごとの JSON になっていない")
    quoted = [0, 0]
    for n, side in enumerate(order):
        row, body = doc.get(NAMES[n]), plain(texts[side])
        require(isinstance(row, dict) and isinstance(row.get("points"), dict), f"稿{NAMES[n]} の判定が無い")

        def real(quote, body=body):
            q = plain(str(quote or ""))
            found = len(q) >= 6 and any(q[i:i + 10] in body for i in range(max(1, len(q) - 9)))
            quoted[0], quoted[1] = quoted[0] + found, quoted[1] + 1
            return found

        faults = [f for f in row.get("faults") or [] if isinstance(f, dict) and real(f.get("quote"))]
        broken = [f for f in row.get("broken") or [] if isinstance(f, dict) and f.get("what") and (not f.get("quote") or real(f["quote"]))]
        points, total = {}, 0
        for name, _, weight in tickets.goals(game):
            given = row["points"].get(name)
            require(isinstance(given, dict) and type(given.get("point")) is int and 1 <= given["point"] <= 5, f"稿{NAMES[n]} の「{name}」に、1〜5 の点が無い")
            points[name] = min(given["point"], LINE if any(f.get("item") == name for f in faults) else 5, 5 if given["point"] <= FLOOR or real(given.get("quote")) else FLOOR)
            total += points[name] * weight
        out[side] = dict(total=total, points=points, broken=broken, faults=faults)
    return dict(first=order[0], drafts=out, rank=ranks({s: (bool(r["broken"]), -r["total"]) for s, r in out.items()}), quoted=round(quoted[0] / quoted[1], 2) if quoted[1] else None)


def ranks(keys):
    """{稿: 並べる鍵} → {稿: 順位}。同じ鍵は同じ順位（1・1・3）。"""
    return {s: 1 + sum(other < k for other in keys.values()) for s, k in keys.items()}


def settle(votes):
    """2枚の合計で順位を決める。約束を破ったとするのは、2枚とも挙げた時だけ。"""
    sides = sorted(votes[0]["drafts"])
    rank = ranks({s: (all(v["drafts"][s]["broken"] for v in votes), -sum(v["drafts"][s]["total"] for v in votes)) for s in sides})
    tops = [{s for s, n in v["rank"].items() if n == 1} for v in votes]
    # 並べる順を変えても同じ稿が1位の時だけ、勝ちと呼ぶ。
    return dict(rank=rank, winner=next(iter(tops[0])) if len(tops[0]) == 1 and all(t == tops[0] for t in tops) else "split")


def agree(mine, theirs):
    """2つの順位が、同じ向きに並べた組の数。theirs（人の順位）で同じ位の組は、数えない。→ (合った組, 全部の組)"""
    pairs = [(x, y) for x, y in combinations(sorted(theirs), 2) if theirs[x] != theirs[y]]
    return sum((mine[x] < mine[y]) == (theirs[x] < theirs[y]) and mine[x] != mine[y] for x, y in pairs), len(pairs)


def tally(results):
    """何組かの勝敗と、判定役の癖。"""
    count = Counter(r["winner"] for r in results)
    votes = [v for r in results for v in r["votes"]]
    tops = [v for v in votes if sum(n == 1 for n in v["rank"].values()) == 1]
    return dict(wins={s: count[s] for s in SIDES if count[s]}, split=count["split"], sets=len(results),
                first_seen_wins=round(sum(v["rank"][v["first"]] == 1 for v in tops) / len(tops), 2) if tops else None)


def compare(ask, drafts, call):
    texts = dict(zip(SIDES, drafts))
    votes = [read(call(s["prompt"]), s["order"], texts) for s in sheets(ask, *drafts)]
    return dict(settle(votes), votes=votes)


def lay(folder, ask, *drafts):
    """判定の票を2枚と、どれがどれかの鍵を置く。鍵は、票とは別の所に置く。"""
    folder.mkdir(parents=True, exist_ok=True)
    keys = []
    for n, s in enumerate(sheets(ask, *drafts), 1):
        write_text(folder / f"duel.r{n}.judge.md", s["prompt"] + f"\n<!-- 返事の置き場所：duel.r{n}.judge.answer.json -->\n")
        keys.append(s["order"])
    save(folder / "done" / "duel.key.json", dict(orders=keys, drafts=dict(zip(SIDES, drafts))))
    return [str(folder / f"duel.r{n}.judge.md") for n in (1, 2)]


def collect(folder):
    key = json.loads(read_text(folder / "done" / "duel.key.json"))
    votes = []
    for n, order in enumerate(key["orders"], 1):
        path = folder / f"duel.r{n}.judge.answer.json"
        require(path.is_file(), f"{path.name} がまだ無い")
        votes.append(read(read_text(path), order, key["drafts"]))
    return dict(settle(votes), votes=votes)


__all__ = ["agree", "brief", "collect", "compare", "lay", "ranks", "read", "settle", "sheets", "tally"]
