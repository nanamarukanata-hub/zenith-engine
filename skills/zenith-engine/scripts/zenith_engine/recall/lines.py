"""台詞の索引と、声の実測。1行1件の JSONL を読む。

作者の台詞集を探し、その人物が実際にどう話してきたかを数える。
項目は characterId・character・work・scene・source・text の6つ。
"""
from collections import Counter
import json
from pathlib import Path
import re

from ..base import ZenithError, parse_json, read_text, require, shape

FIELDS = "characterId character work scene source text".split()
MORE = "to mood at"       # 相手・様子・原作の時点。無くてもよい
NEED, ALL = set(FIELDS), {*FIELDS, *MORE.split()}
FIRST = ["私", "僕", "俺", "あたし", "わたし", "わたくし", "自分"]


def sound(row, good=set()):  # noqa: B006
    """形が正しい行か。項目の並びは何万行も同じなので、一度確かめた並びを覚えておく。"""
    if type(row) is not dict:
        return False
    keys = tuple(row)
    if keys not in good:
        if not NEED <= row.keys() <= ALL:
            return False
        good.add(keys)
    try:
        "".join(row.values())
    except TypeError:
        return False
    return bool(row["text"].strip())


class Lines:
    def __init__(self, rows):
        self.rows, self.skipped = list(rows), 0

    @classmethod
    def read(cls, *paths, lenient=False):
        """lenient なら、壊れた行を数えて飛ばす（サーバー用）。そうでなければ、どこが壊れているかを知らせて止まる。"""
        rows, skipped = [], 0
        for path in paths:
            lines = [x for x in enumerate(read_text(path, 256 * 1024 * 1024).split("\n"), 1) if x[1].strip()]
            try:
                # 1行ずつ読むより速い。壊れた行がある時だけ、下で1行ずつ確かめる。
                found = json.loads("[" + ",".join(line for _, line in lines) + "]")
            except json.JSONDecodeError:
                found = []
            for row in found:
                if type(row) is dict and "characterId" not in row and "character" in row:
                    row["characterId"] = row["character"]
            if len(found) != len(lines) or not all(map(sound, found)):
                found = []
                for n, line in lines:
                    try:
                        row = parse_json(line, f"{path} {n}行目")
                        if isinstance(row, dict):
                            row.setdefault("characterId", row.get("character"))
                        shape(row, " ".join(FIELDS), MORE, f"{path} {n}行目")
                        require(sound(row), f"{path} {n}行目：項目は文字列で、text は空にしない")
                        found.append(row)
                    except ZenithError:
                        if not lenient:
                            raise
                        skipped += 1
            rows += found
        out = cls(rows)
        out.skipped = skipped
        return out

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


def corpora(work, need=True):
    """作品の lines/ に置いた台詞集を全部読む。"""
    folder = work.root / "lines"
    paths = sorted(folder.glob("*.jsonl")) if folder.is_dir() else []
    if not paths and need:
        raise ZenithError("lines/ に台詞集（.jsonl）が無い。`zenith voice gather` で、確定稿や手元の資料から作れる")
    return Lines.read(*paths)


__all__ = ["Lines", "Path", "corpora"]
