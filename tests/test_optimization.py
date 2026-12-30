"""検索順位の互換性、辞書の分離、確認票の入力検査。"""
from collections import Counter
import unittest

from tests import test_check
from zenith_engine.base import ZenithError, ident
from zenith_engine.check import claims
from zenith_engine.lang.lexicon import Lexicon
from zenith_engine.recall.index import Index, terms


class Verification(test_check.Base):
    def test_missing_items_and_bad_quote_are_incomplete(self):
        card = self.card(length=[1, 400])
        body = test_check.Claims.body
        self.body = body
        template = test_check.Claims.answers(self, card)
        for key, bad in (("typo", {"answer": "absent"}), ("new", {"items": [{"quote": "存在しない文章", "text": "新事実"}]}),
                         ("stock:key", {"value": False}), ("stock:key", {"value": "不明"})):
            with self.subTest(key=key, bad=bad):
                data = {"answers": [dict(id=key, **bad) if a["id"] == key else a for a in template["answers"]]}
                got = claims.judge(self.work, card, body, data)
                self.assertEqual(got["status"], "incomplete")
                self.assertIn(key, got["unanswered"])

    def test_duplicate_id_and_wrong_scene(self):
        card = self.card(length=[1, 400])
        self.body = test_check.Claims.body
        data = test_check.Claims.answers(self, card)
        self.assertEqual(claims.judge(self.work, card, self.body, dict(data, scene="other"))["status"], "stale")
        data["answers"].append(data["answers"][0])
        with self.assertRaises(ZenithError):
            claims.judge(self.work, card, self.body, data)


class Search(unittest.TestCase):
    def test_invalid_directory_ids(self):
        for key in (".", ".."):
            with self.assertRaises(ZenithError):
                ident(key)
        self.assertEqual(ident("a.b"), "a.b")

    def test_lexicons_do_not_share_changes(self):
        plain = Lexicon()
        custom = Lexicon([{"w": "未知語", "same": ["独自呼称"]}])
        self.assertIn("独自呼称", custom.key("未知語"))
        self.assertNotIn("独自呼称", plain.key("未知語"))
        self.assertNotIn("独自呼称", Lexicon().key("未知語"))

    def test_top_k_matches_full_sort(self):
        docs = {f"f{i}": f"港の鍵 番号{i % 11}" for i in range(300)}
        docs["other"] = "船"
        idx = Index(docs)
        for query in ("鍵", "港の鍵", "不存在", "番号0"):
            want, score = Counter(terms(query)), Counter()
            for word, w in idx.lexicon.expand(query).items():
                for t, n in terms(word).items():
                    if len(t) > 1 or len(word) == 1:
                        want[t] = max(want[t], n * w)
            for t, q in want.items():
                for i, n in idx.post.get(t, ()):
                    score[i] += q * idx.weight(t) * n * 2.2 / (n + 1.2 * (0.4 + 0.6 * idx.size[i] / idx.mean))
            boost = {"f1": 2, "f2": 0, "other": 3}
            for i, key in enumerate(idx.ids):
                if key in boost and score[i]:
                    score[i] *= boost[key]
            ranked = sorted(((s, -i) for i, s in score.items() if s > 0), reverse=True)
            for limit in (0, 1, 10, 500, -1):
                expected = [(idx.ids[-i], round(s, 3)) for s, i in ranked[:limit]]
                self.assertEqual(idx.search(query, limit, boost), expected)
