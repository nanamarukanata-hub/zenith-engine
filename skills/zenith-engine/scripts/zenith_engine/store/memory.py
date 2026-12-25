"""忘れていく読者。最後に触れてから何字読ませたかで、覚えている度合いを出す。

「1度触れたことを4万字のあいだ覚えている。触れた回数だけ長くもつ」は、文庫1冊を3つに割った目安で、
人で確かめた値ではない。作品に合わなければ、zenith.json の memory で変える。
"""
from ..base import norm
from .commit import latest
from .timeline import place

KEEP = 40000
STEPS = ((0.1, 5), (0.3, 4), (0.6, 3), (1.0, 2))


def fresh(gone, times, keep=KEEP):
    """5 は読んだばかり、1 は忘れている。"""
    part = gone / (keep * max(1, times))
    return next((n for limit, n in STEPS if part < limit), 1)


def channel(card):
    return card.get("channel", "main")


class Reader:
    """この場面にたどり着いた読者。本編の場面なら、本編だけを読んできた人とみなす。"""

    def __init__(self, work, card=None):
        self.work, self.keep = work, work.config.get("memory", KEEP)
        self.at = place(card["at"]) if card else (10**9, 0)
        lineage = work.lineage(card.get("branch") if card else None)
        only = channel(card) == "main" if card else False
        usual = work.config.get("length", [1500, 3000])
        sizes, texts = {}, {}
        for row in work.journal.live(lineage):
            if row.get("draft") and place(row["at"]) < self.at:
                sizes[row["id"]] = (place(row["at"]), row["draft"]["chars"])
        self.cast = {}
        for key, c in work.cards.items():
            where = place(c["at"])
            if where >= self.at or c.get("branch", work.branch) not in lineage:
                continue
            if only and channel(c) != "main":
                sizes.pop(key, None)
                continue
            texts[key] = latest(work, key)
            self.cast[key] = set(c["cast"])
            if key not in sizes:
                sizes[key] = (where, len(texts[key].strip()) if texts[key] else sum(c.get("length", usual)) // 2)
        self.scenes, self.end, total = [], {}, 0
        for key, (where, size) in sorted(sizes.items(), key=lambda x: (x[1][0], x[0])):
            total += size
            self.scenes.append((where, key))
            self.end[key] = total
        self.total, self.texts = total, texts

    def read(self, where):
        """その位置の場面を読み終えるまでの字数。"""
        return max((self.end[key] for at, key in self.scenes if at <= where), default=0)

    def recall(self, places):
        """(度合い, 最後に触れてからの字数, 最後の位置)。まだ一度も触れていなければ None。"""
        seen = sorted({p for p in places if p < self.at})
        if not seen:
            return None
        gone = self.total - self.read(seen[-1])
        return fresh(gone, len(seen), self.keep), gone, seen[-1]

    def met(self, who):
        """その人物が出たか、名前の挙がった場面の位置。"""
        names = [norm(n) for n in self.work.names(who)]
        return [at for at, key in self.scenes if who in self.cast.get(key, ()) or self.texts.get(key) and any(n in norm(self.texts[key]) for n in names)]
