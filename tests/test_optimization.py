"""検索順位の互換性、辞書の分離、確認票の入力検査。"""
from collections import Counter
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import tracemalloc
import unittest

from tests import test_check
from zenith_engine.base import ZenithError, ident, read_text
from zenith_engine.check import claims, habit
from zenith_engine.connect import models
from zenith_engine.lang.lexicon import Lexicon
from zenith_engine.lang.trace import Flat, leaks, traces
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


class Reading(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.path = Path(box.name) / "稿.txt"

    def test_a_small_file_takes_a_small_buffer(self):
        """上限の16MBを毎回確保すると、Windows では、500話の status だけで4秒かかる。"""
        self.path.write_text("港の朝。\n" * 200, encoding="utf-8", newline="\n")
        read_text(self.path)
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        self.assertEqual(read_text(self.path), "港の朝。\n" * 200)
        self.assertLess(tracemalloc.get_traced_memory()[1], 200_000)

    def test_limits(self):
        self.path.write_bytes(b"a" * 10)
        self.assertEqual(read_text(self.path, 10), "a" * 10)
        with self.assertRaisesRegex(ZenithError, "超えている"):
            read_text(self.path, 9)
        self.path.write_bytes(b"")
        self.assertEqual(read_text(self.path), "")
        for bad in (self.path.parent, self.path.with_name("無い.txt")):
            with self.assertRaisesRegex(ZenithError, "通常のファイルが無い"):
                read_text(bad)


class Phrases(unittest.TestCase):
    def test_heavy_matches_the_plain_loop(self):
        rng = random.Random(7)
        for _ in range(3000):
            strong = {"".join(rng.choices("港鍵のを", k=rng.randint(9, 12))) for _ in range(rng.randint(0, 6))}
            part = "".join(rng.choices("港鍵のを", k=rng.randint(10, 16)))
            if strong and rng.random() < .5:
                part = part[:2] + rng.choice(sorted(strong)) + part[:3]
            want = len(habit.LEAD.sub("", part)) >= habit.LONG + 3 and len(habit.KEYS.findall(part)) >= 3 or any(c in part for c in strong)
            self.assertEqual(habit.heavy(part, strong, set(map(len, strong))), want, (part, strong))

    def test_shared_finds_the_same_places(self):
        same = "錆びた鍵束を古い机の隅へ投げた"
        old = [habit.trace(f"　朝の港は静かだった。{same}。\n", "s1"), habit.trace("　誰も来ない一日になった。\n", "s2")]
        now = habit.trace(f"　夜の灯台に人がいた。{same}。\n　それきり誰も口を開かなかった。\n", "s3")
        self.assertEqual([(quote, [t.name for t in who]) for _, quote, who in habit.shared(now, old)], [(same, ["s1"])])
        self.assertEqual(list(habit.shared(now, old[1:])), [])
        self.assertEqual(list(habit.shared(now, [])), [])


class Secrets(unittest.TestCase):
    def test_leaks_agrees_with_traces(self):
        secret = dict(words=["通信筒", "書き換えた", "嵐の夜", "偽物"], read=["つうしんとう", "にせもの"], alias=["例の筒"])
        lines = ["通信の筒を見た。", "つうしん　とうを拾った。", "書き、そして換えた。", "嵐が来た夜だった。", "偽の物だ。", "ニセモノだ。", "例の筒は棚にある。", "何も言わなかった。", ""]
        found = [bool(traces(Flat(t), secret)) for t in lines]
        self.assertEqual([leaks(Flat(t), secret) for t in lines], found)
        self.assertIn(True, found)
        self.assertIn(False, found)


class Commands(unittest.TestCase):
    """--via command と、zenith.json の models.command。"""

    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.home = Path(box.name) / "手元の モデル"
        self.home.mkdir()

    def line(self, code, *args):
        path = self.home / f"話す 道具{len(list(self.home.iterdir()))}.py"
        path.write_text(code, encoding="utf-8")
        return " ".join(f'"{x}"' for x in (sys.executable, path, *args))

    def test_spaces_and_quotes(self):
        echo = "import sys\nsys.stdout.buffer.write((repr(sys.argv[1:]) + sys.stdin.buffer.read().decode('utf-8')).encode('utf-8'))"
        self.assertEqual(models.command("こんにちは\n次の行", line=self.line(echo, "a b", "c"))["text"], "['a b', 'c']こんにちは\n次の行")

    def test_failures_are_told_in_words(self):
        cases = {"起動できない": '"' + str(self.home / "無い道具.exe") + '"',
                 "UTF-8 ではない": self.line("import sys\nsys.stdout.buffer.write('失敗'.encode('cp932'))"),
                 "失敗した：だめ": self.line("import sys\nsys.stderr.buffer.write('だめ'.encode('utf-8'))\nsys.exit(3)")}
        for want, line in cases.items():
            with self.subTest(want), self.assertRaisesRegex(ZenithError, want):
                models.command("x", line=line)
        with self.assertRaisesRegex(ZenithError, "待っても答えない"):
            models.command("x", line=self.line("import time\ntime.sleep(20)"), timeout=.5)


class Steady(unittest.TestCase):
    def test_worn_phrases_do_not_depend_on_the_run(self):
        """票を作る時と返事を確かめる時は、別々に起動する。選ぶ物が違えば、知らせていない言い方で叱ることになる。"""
        code = ("import json,sys;sys.path[:0]=json.loads(sys.argv[1]);from zenith_engine.lang.text import Page;from zenith_engine.rp.worn import clauses;"
                "print(json.dumps(list(clauses(Page(sys.argv[2])))))")
        said = "「" + "、".join(["絶対に離さない", "今夜は帰さない", "心配は要らない", "その目で見るな", "黙って座れ馬鹿", "全部覚えている", "少し休まないか", "潮の匂いがする"]) + "」"
        runs = [subprocess.run([sys.executable, "-c", code, json.dumps(sys.path), said], capture_output=True, env={**os.environ, "PYTHONHASHSEED": str(n)}, check=True).stdout for n in range(4)]
        self.assertEqual(len(set(runs)), 1)
        self.assertEqual(len(json.loads(runs[0])), 8)
