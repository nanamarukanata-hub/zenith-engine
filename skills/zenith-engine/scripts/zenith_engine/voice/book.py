"""台詞集を、人ごとに引く。数えた結果は、1つの作業の間だけ覚えておく。"""
from collections import Counter, defaultdict
import re

from ..base import require
from .profile import Guess, thin, traits

SPLIT = re.compile(r"[^ぁ-んーァ-ヴ一-龠々〆]+")
HONOR = "さん|さま|様|くん|君|ちゃん|たん|殿|どの|氏|先生|先輩|嬢|坊|っち"
SOLID = "一-龠々ァ-ヴー"
COUNTED = 5000       # 1人について特徴を数える台詞の上限。超えた分は、前から後ろまで均等に間引く


def of(work):
    """作品の台詞集。無ければ None。1つの作品につき、1度だけ読む。"""
    if not hasattr(work, "_book"):
        from ..recall.lines import corpora
        from ..store.rights import closed
        found = corpora(work, need=False)
        work._book = make(found, {who: work.names(who) for who in work.people}, closed(work, {r["work"] for r in found.rows})) if found.rows else None
    return work._book


def make(lines, names=None, shut=()):
    """時点の上限を当てた台詞集から作る。"""
    return Book(lines.rows, names, shut, lines.spots, lines.unsure, lines.notes)


def parts(text):
    return {p for p in SPLIT.split(text) if 2 <= len(p) <= 10}


class Book:
    def __init__(self, rows, names=None, shut=(), spots=None, unsure=(), notes=()):
        """spots は、行を外す前の並びでの位置。unsure は、数えるだけで見本に出さない行の id。"""
        rows = list(rows)
        self.by, self.unsure, self.notes = defaultdict(list), unsure, notes
        self.order = dict(zip(range(len(rows)) if spots is None else spots, rows, strict=True))
        self.where = {id(r): n for n, r in self.order.items()}
        for r in rows:
            self.by[r["characterId"]].append(r)
        self.names = {who: {r["character"] for r in thin(v, 200)} | set((names or {}).get(who, ())) for who, v in self.by.items()}
        for who, words in (names or {}).items():
            self.names.setdefault(who, set(words))
        self.shut, self._kept = set(shut), {}

    def _once(self, key, make):
        if key not in self._kept:
            self._kept[key] = make()
        return self._kept[key]

    def name(self, who):
        return self.by[who][0]["character"] if self.by.get(who) else who

    def find(self, word):
        """ID か名前から、人物の ID を引く。"""
        if word in self.by:
            return word
        found = [who for who, words in self.names.items() if word in words and self.by.get(who)]
        some = "、".join(f"{self.name(w)}（{w}）" for w in sorted(self.by, key=lambda w: -len(self.by[w]))[:12])
        require(len(found) == 1, f"「{word}」は{len(found)}人いる。ID で書く：{'、'.join(found)}" if found else f"「{word}」の台詞が無い。台詞の多い人は {some}" + "".join(f"。{x}" for x in self.notes))
        return found[0]

    def rows(self, who, to=None):
        found = self.by.get(who, [])
        return [r for r in found if r.get("to") == to] if to else found

    def before(self, row):
        """直前の、相手の台詞。同じ作品の同じ場面で、すぐ前の行が別の人の時だけ。"""
        last = self.order.get(self.where[id(row)] - 1)
        same = last and id(last) not in self.unsure and all(last[k] == row[k] for k in ("work", "scene")) and last["characterId"] != row["characterId"]
        return last if same else None

    def traits(self, who, to=None):
        """相手が分かっていて、その相手への台詞が足りる時は、相手別に数える。"""
        rows = self.rows(who, to)
        if to is not None and len(rows) < 20:
            return self.traits(who)
        return self._once(("traits", who, to), lambda: traits(thin(rows, COUNTED)))

    def guess(self, cast, least=24):
        """場面にいる人どうしで比べる物差し。台詞の少ない人は、比べても当たらないので外す。"""
        key = frozenset(w for w in cast if len(self.by.get(w, ())) >= least)
        return self._once(("guess", key), lambda: Guess({w: self.by[w] for w in sorted(key)}) if len(key) >= min(2, least) else None)

    def called(self):
        """ほかの人の名を拾う形と、名前 → 人物。1字の名は、別の語に当たるので使わない。"""
        def make():
            owner = {}
            for who, words in self.names.items():
                for w in words:
                    if len(w) > 1:
                        owner[w] = None if w in owner and owner[w] != who else who
            if not owner:
                return None, owner
            solid = [w for w in owner if re.search(f"[{SOLID}]", w)]
            soft = [w for w in owner if w not in solid]
            longest = lambda ws: "|".join(map(re.escape, sorted(ws, key=len, reverse=True))) or "(?!)"  # noqa: E731
            return re.compile(f"(?<![{SOLID}])(?:(?P<a>{longest(solid)})(?P<x>{HONOR})?(?![{SOLID}])|(?<![ぁ-ん])(?P<b>{longest(soft)})(?:(?P<y>{HONOR})|(?=[はがをにのもと、。！？!?…―]|$)))"), owner
        return self._once("called", make)

    def calls(self, who):
        """本人が、ほかの人をどう呼んできたか。{相手: {呼び方: 回数}}"""
        def make():
            out = defaultdict(Counter)
            for r in self.by.get(who, ()):
                for target, form in self.addressed(r["text"]):
                    if target != who:
                        out[target][form] += 1
            return out
        return self._once(("calls", who), make)

    def addressed(self, text):
        pattern, owner = self.called()
        for m in pattern.finditer(text) if pattern else ():
            name = m["a"] or m["b"]
            if owner[name]:
                yield owner[name], name + (m["x"] or m["y"] or "")

    def habits(self, who, cast=(), least=3, top=12):
        """ほかの人があまり言わない、本人の口癖。[(言い回し, 本人の行数, ほかの人の行数)]"""
        rest = sorted((w for w in (cast or self.by) if w != who and self.by.get(w)), key=lambda w: -len(self.by[w]))[:12]

        def make():
            mine, size = self.phrases(who), max(1, min(1500, len(self.by.get(who, ()))))
            others, total = Counter(), max(1, sum(min(1500, len(self.by[w])) for w in rest))
            for w in rest:
                others.update(self.phrases(w))
            rows = [(p, n, others[p]) for p, n in mine.items() if n >= least and n / size > 3 * (others[p] + .5) / total]
            return sorted(rows, key=lambda r: (-r[1] * min(6, len(r[0])), r[0]))
        return self._once(("habits", who, frozenset(rest), least), make)[:top]

    def phrases(self, who):
        """句読点で区切った短い言い回しと、それを含む行の数。人の名を含む物は、口癖に数えない。"""
        def make():
            pattern, _ = self.called()
            c = Counter(p for r in thin(self.by.get(who, []), 1500) for p in parts(r["text"]))
            return Counter({p: n for p, n in c.items() if n > 1 and not (pattern and pattern.search(p))})
        return self._once(("phrases", who), make)
