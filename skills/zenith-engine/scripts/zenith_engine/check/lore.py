"""稿を、読み込んだ原作資料と突き合わせる。資料が無ければ、何も言わない。"""
from ..lore.book import of
from ..lore.match import Match
from .rules import make


def check(work, page, voices, view, lexicon):
    """人物表に呼び方の決まりがある組は、そちらの検査に任せる。"""
    lore = of(work)
    if lore is None:
        return []
    rows, out = {r.id: r for r in lore.rows}, []
    for rule, a, b, quote, detail, key in Match(lore, page, voices, view.cast, view.pov, lexicon).run():
        row = rows[key]
        if rule == "lore_call" and row.to in work.people.get(row.who, {}).get("calls", {}):
            continue
        out.append(make(rule, a, quote, detail, end=b, lore=key))
    return out
