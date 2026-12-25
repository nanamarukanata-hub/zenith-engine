"""伏せた2稿の比較。順を入れ替えて2度見せ、両方で同じ稿が選ばれた時だけ勝ちに数える。

別々に採点させるより、2稿を同時に見せるほうが人の好みに近い。判定役の癖（先に出たほう、長いほうを選ぶ）は、入れ替えと検定で測る。
"""
from collections import Counter
import hashlib
import json

from ..base import read_text, require, save, write_text
from ..direct import tickets
from ..direct.extract import document

NAMES = ("甲", "乙")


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


def sheets(ask, a, b):
    """甲乙を入れ替えた2枚の票。どちらが先かは、中身から決まる（毎回同じになり、偏りも出ない）。"""
    first = int(hashlib.sha256((a + "\0" + b).encode()).hexdigest(), 16) % 2
    orders = [("a", "b"), ("b", "a")][first:] + [("a", "b"), ("b", "a")][:first]
    text = {"a": a, "b": b}
    return [dict(order=o, prompt=tickets.judge(ask, text[o[0]].strip("\n"), text[o[1]].strip("\n"))) for o in orders]


def read(raw, order):
    """判定を、稿の名前に直す。引用が稿に無くても、勝敗は変えない（数だけ残す）。"""
    doc = document(raw)
    require(isinstance(doc, dict) and doc.get("winner") in ("X", "Y", "tie"), "判定に winner が無い")
    who = {"X": order[0], "Y": order[1], "tie": "tie"}
    return dict(winner=who[doc["winner"]], margin=doc.get("margin", 1), reason=doc.get("reason", ""), first=order[0],
                **{order[0]: doc.get("x", {}), order[1]: doc.get("y", {})})


def settle(votes):
    """両方の順で同じ稿が選ばれたら勝ち。割れたら引き分け。"""
    picks = [v["winner"] for v in votes]
    return picks[0] if len(set(picks)) == 1 else "split"


def quotes(votes, texts):
    """判定が挙げた引用のうち、本当に稿にある割合。低ければ、読まずに決めている。"""
    from ..check.secrets import plain
    seen = [(plain(str(v[s].get(k, ""))), s) for v in votes for s in ("a", "b") for k in ("best", "worst") if isinstance(v.get(s), dict) and v[s].get(k)]
    body = {s: plain(t) for s, t in texts.items()}
    hit = sum(any(q[i:i + 10] in body[s] for i in range(0, max(1, len(q) - 9))) for q, s in seen if len(q) >= 10)
    return round(hit / len(seen), 2) if seen else None


def tally(results):
    """何組かの勝敗と、判定役の癖。"""
    count = Counter(r["winner"] for r in results)
    votes = [v for r in results for v in r["votes"]]
    return dict(a=count["a"], b=count["b"], split=count["split"] + count["tie"], pairs=len(results), votes_a=sum(v["winner"] == "a" for v in votes), votes_b=sum(v["winner"] == "b" for v in votes),
                first_seen_wins=round(sum(v["winner"] == v["first"] for v in votes) / len(votes), 2) if votes else None)


def compare(ask, a, b, call):
    votes = [read(call(s["prompt"]), s["order"]) for s in sheets(ask, a, b)]
    return dict(winner=settle(votes), votes=votes, quoted=quotes(votes, {"a": a, "b": b}))


def lay(folder, ask, a, b):
    """判定の票を2枚と、どちらがどちらかの鍵を置く。鍵は、票とは別の所に置く。"""
    folder.mkdir(parents=True, exist_ok=True)
    keys = []
    for n, s in enumerate(sheets(ask, a, b), 1):
        write_text(folder / f"duel.r{n}.judge.md", s["prompt"] + f"\n<!-- 返事の置き場所：duel.r{n}.judge.answer.json -->\n")
        keys.append(s["order"])
    save(folder / "done" / "duel.key.json", dict(orders=keys, a=a, b=b))
    return [str(folder / f"duel.r{n}.judge.md") for n in (1, 2)]


def collect(folder):
    key = json.loads(read_text(folder / "done" / "duel.key.json"))
    votes = []
    for n, order in enumerate(key["orders"], 1):
        path = folder / f"duel.r{n}.judge.answer.json"
        require(path.is_file(), f"{path.name} がまだ無い")
        votes.append(read(read_text(path), order))
    return dict(winner=settle(votes), votes=votes, quoted=quotes(votes, {"a": key["a"], "b": key["b"]}))


__all__ = ["NAMES", "brief", "collect", "compare", "lay", "settle", "sheets", "tally"]
