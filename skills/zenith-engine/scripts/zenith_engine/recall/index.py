"""設定を、言い回しの違いを越えて探す。漢字1字と2字の並びを索引にした BM25。

外部の辞書や学習済みモデルは要らない。言い換えと読みは lang/lexicon.txt と、作品の words で補う。
"""
from collections import Counter
from math import log
from heapq import nlargest
import re

from ..base import norm
from ..lang.lexicon import Lexicon

RUN = re.compile(r"[一-龠々〆ヶ]+|[ァ-ヴー]+|[ぁ-ん]+|[a-z0-9]+")
KANJI = re.compile(r"[一-龠々]")
# 助詞や補助動詞だけの並びは、似ていることの証拠にならない。
EMPTY = set("する した して いる いた ある あっ あり なる なっ れる られ から まで ので のに けど こと もの よう そう この その あの どの どう どこ だれ なに "
            "には では とは へは をは での への との とも でも にも れて れた った って ってい てい ている です ます まし でし たら れば ない なか かっ けれ られる せる させ".split())


def terms(text):
    """文 → 索引語と重み。"""
    out = Counter()
    for m in RUN.finditer(norm(text)):
        run = m[0]
        if KANJI.match(run):
            for ch in run:
                out[ch] += 0.6
            for i in range(len(run) - 1):
                out[run[i:i + 2]] += 1.2
        elif "ァ" <= run[0] <= "ヴ" or run[0].isascii():
            out[run] += 1.5
            if len(run) > 3:
                for i in range(len(run) - 1):
                    out[run[i:i + 2]] += 0.3
        else:
            for i in range(len(run) - 1):
                if run[i:i + 2] not in EMPTY:
                    out[run[i:i + 2]] += 0.35
    return out


class Index:
    def __init__(self, docs, lexicon=None):
        """docs: ID → 本文。"""
        self.lexicon = lexicon or Lexicon()
        self.ids = list(docs)
        self.size, self.post = [], {}
        for i, key in enumerate(self.ids):
            row = terms(docs[key])
            self.size.append(sum(row.values()) or 1)
            for t, n in row.items():
                self.post.setdefault(t, []).append((i, n))
        self.mean = sum(self.size) / max(1, len(self.size))
        self._norm = [1.2 * (0.4 + 0.6 * size / self.mean) for size in self.size]

    def weight(self, term):
        found = len(self.post.get(term, ()))
        return log(1 + (len(self.ids) - found + 0.5) / (found + 0.5)) if found else 0

    def search(self, query, limit=10, boost=None):
        """(ID, 点) を点の高い順に返す。広げた語は1語として扱い、元の語より軽くする。"""
        score, want = Counter(), Counter(terms(query))
        for word, w in self.lexicon.expand(query).items():
            for t, n in terms(word).items():
                # 言い換えの漢字1字は、関係のない語まで連れてくる。1字の語そのものだけを使う。
                if len(t) > 1 or len(word) == 1:
                    want[t] = max(want[t], n * w)
        for t, q in want.items():
            idf = self.weight(t)
            for i, n in self.post.get(t, ()):
                score[i] += q * idf * n * 2.2 / (n + self._norm[i])
        if boost:
            for i in score:
                if self.ids[i] in boost and score[i]:
                    score[i] *= boost[self.ids[i]]
        candidates = ((s, -i) for i, s in score.items() if s > 0)
        ranked = nlargest(limit, candidates) if limit >= 0 else sorted(candidates, reverse=True)[:limit]
        return [(self.ids[-i], round(s, 3)) for s, i in ranked]


def text_of(work, fact):
    names = work.name(fact["about"]) if fact.get("about") in work.people else fact.get("about", "")
    return " ".join(str(v) for v in (fact["text"], names, fact.get("attr", ""), fact.get("value", "")))


def of_work(work, only=None):
    docs = {k: text_of(work, f) for k, f in work.facts.items() if only is None or k in only}
    return Index(docs, Lexicon(work.words))
