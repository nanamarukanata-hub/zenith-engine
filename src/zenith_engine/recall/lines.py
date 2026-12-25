"""台詞の索引と、声の実測。1行1件の JSONL を読む。

作者の台詞集を探し、その人物が実際にどう話してきたかを数える。
項目は characterId・character・work・scene・source・text の6つ。
"""
from collections import Counter
from pathlib import Path
import re

from ..base import ZenithError, parse_json, read_text, require, shape

FIELDS = "characterId character work scene source text".split()
FIRST = ["私", "僕", "俺", "あたし", "わたし", "わたくし", "自分"]


class Lines:
    def __init__(self, rows):
        self.rows = list(rows)

    @classmethod
    def read(cls, *paths):
        rows = []
        for path in paths:
            for n, line in enumerate(read_text(path, 256 * 1024 * 1024).split("\n"), 1):
                if line.strip():
                    row = shape(parse_json(line, f"{path} {n}行目"), " ".join(FIELDS), "", f"{path} {n}行目")
                    require(all(isinstance(row[k], str) for k in FIELDS) and row["text"].strip(), f"{path} {n}行目：項目は文字列で、text は空にしない")
                    rows.append(row)
        return cls(rows)

    def _match(self, character="", work="", scene=""):
        return [r for r in self.rows if (not character or character in (r["characterId"], r["character"]))
                and (not work or work == r["work"]) and (not scene or scene in r["scene"])]

    def search(self, query="", character="", work="", scene="", limit=20):
        """本文に出る回数×3、話者名に含めば2、場面名に含めば1。同点は書かれた順。"""
        limit, found = min(200, max(1, limit)), []
        if not any((query, character, work, scene)):
            return []
        for i, r in enumerate(self._match(character, work, scene)):
            score = r["text"].count(query) * 3 + 2 * (query in r["character"]) + (query in r["scene"]) if query else 1
            if score:
                found.append((-score, i, r))
        found.sort(key=lambda t: t[:2])
        return [dict(r, score=-s) for s, _, r in found[:limit]]

    def people(self):
        out = {}
        for r in self.rows:
            p = out.setdefault(r["characterId"], dict(id=r["characterId"], names=[], works=[], lines=0))
            p["lines"] += 1
            for key, value in (("names", r["character"]), ("works", r["work"])):
                if value not in p[key]:
                    p[key].append(value)
        return list(out.values())

    def voice(self, character, work="", scene="", samples=20):
        rows = self._match(character, work, scene) if character else []
        if not rows:
            return None
        n = len(rows)
        ends = Counter(t[-2:] for t in (re.sub(r"[「」『』！？!?…、。\s]+$", "", r["text"]) for r in rows) if t)
        rate = lambda chars: round(sum(any(c in r["text"] for c in chars) for r in rows) / n, 3)  # noqa: E731
        return dict(character=rows[0]["character"], lines=n, average=round(sum(len(r["text"]) for r in rows) / n, 2),
                    exclaim=rate("！!"), question=rate("？?"), pause=rate("…‥"),
                    endings=[[e, c] for e, c in ends.most_common(5)],
                    first={w: c for w in FIRST if (c := sum(w in r["text"] for r in rows))},
                    works=list(dict.fromkeys(r["work"] for r in rows)),
                    samples=[r["text"] for r in rows[:min(200, max(1, samples))]])


def corpora(work):
    """作品の lines/ に置いた台詞集を全部読む。"""
    folder = work.root / "lines"
    paths = sorted(folder.glob("*.jsonl")) if folder.is_dir() else []
    if not paths:
        raise ZenithError("lines/ に台詞集（.jsonl）が無い。`zenith lines --gather` で確定稿から作れる")
    return Lines.read(*paths)


def gather(work):
    """確定稿から、話者が確かな台詞だけを集める。"""
    from ..lang.speakers import attribute
    from ..lang.text import Page
    from ..script.check import flat, speakers
    from ..script.zs import parse
    out = []
    for key, card in work.cards.items():
        path = work.root / "accepted" / f"{key}.txt"
        if path.is_file():
            voices = flat(parse(read_text(path), key), speakers(work))[2] if work.config["form"] == "game" else attribute(Page(read_text(path)), work, card["cast"])
            for v in voices:
                if v.sure:
                    out.append(dict(characterId=v.who, character=work.people[v.who]["name"], work=work.config["title"],
                                    scene=card.get("title") or card.get("place") or key, source=key, text=v.piece.text))
    return Lines(out)


__all__ = ["Lines", "Path", "corpora", "gather"]
