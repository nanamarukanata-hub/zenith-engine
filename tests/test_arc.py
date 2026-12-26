"""構成の検査。わざと壊した計画は知らせ、正しい計画と、理由のある計画では鳴らさない。"""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/zenith-engine/scripts"))
SPEC = importlib.util.spec_from_file_location("arc_bench", ROOT / "evals/arc/run.py")
bench = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bench)

from zenith_engine import cli  # noqa: E402
from zenith_engine.base import ZenithError, load, save  # noqa: E402
from zenith_engine.check.arc import POINTS, SAMPLE, Arc, inspect  # noqa: E402
from zenith_engine.check.rules import RULES  # noqa: E402
from zenith_engine.direct import flow, tickets  # noqa: E402
from zenith_engine.store import Work, create  # noqa: E402

CASES = json.loads((ROOT / "evals/arc/cases.json").read_text(encoding="utf-8"))
BOOK = next(c["plan"] for c in CASES if c["id"] == "a-o01")
# 長い章が目安の幅に少しかかっている問題。粗い計画では断定しないので、見逃しのまま数えている。
OPEN = {"b-x10"}


class Base(unittest.TestCase):
    def work(self, plan=None, form="novel"):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        root = create(Path(box.name) / "w", "見本", form)
        if plan:
            save(root / "arc.json", plan)
        return Work(root)

    def zenith(self, root, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = cli.main(["--work", str(root), *args])
        return code, out.getvalue()


class Cases(Base):
    def test_every_case(self):
        for case in CASES:
            with self.subTest(case["id"]):
                self.assertEqual(set(bench.run(case)), set() if case["id"] in OPEN else set(case["want"]))

    def test_never_stronger_than_a_warning(self):
        self.assertEqual({grade for rule, (grade, *_) in RULES.items() if rule.startswith("arc_")}, {"warn"})

    def test_a_short_piece_called_a_book_gets_no_ratio(self):
        got = inspect(Arc(self.work(dict(kind="book", rows=[dict(at=1, chars=6000, what="会う"), dict(at=2, chars=6000, what="別れる")]))))
        self.assertEqual(got["findings"], [])
        self.assertIn("1冊の割合を当てていない", got["unseen"][0])

    def test_spelling_mistakes_are_named(self):
        for change, word in ((dict(kind="novel"), "book"), (dict(rows=[]), "空"), (dict(skip={"tie": ""}), "tie"), (dict(skip={"climax": "x"}), "skip"),
                             (dict(rows=[dict(at=2, what="a"), dict(at=1, what="b")]), "前後"), (dict(rows=[dict(at=1, what="a", point="peak")]), "point"),
                             (dict(rows=[dict(at=1, what="a", force=11)]), "1〜10"), (dict(rows=[dict(at=1, what="a", why="")]), "why"), (dict(extra=1), "extra")):
            with self.subTest(change), self.assertRaisesRegex(ZenithError, word):
                Arc(self.work(dict(BOOK, **change)))
        with self.assertRaisesRegex(ZenithError, "台本の作品"):
            Arc(self.work(BOOK, "game"))


class Places(Base):
    def test_the_guide_the_table_and_the_code_agree(self):
        base = ROOT / "skills/zenith-engine"
        guide = (base / "scripts/zenith_engine/guide/planning.md").read_text(encoding="utf-8")
        for key, (_, low, high) in POINTS.items():
            self.assertRegex(guide, rf"\| `{key}` \|[^|]+\| {low}〜{high}％ \|")
        self.assertEqual(re.findall(r"\| `(\w+)` \|$", (base / "references/bunko.md").read_text(encoding="utf-8").split("## 5")[0].split("## 4")[1], re.M), list(POINTS))

    def test_the_command(self):
        work = self.work()
        self.assertEqual(self.zenith(work.root, "arc")[0], 2)
        self.assertEqual(self.zenith(work.root, "arc", "--new")[0], 0)
        self.assertEqual(load(work.root / "arc.json"), SAMPLE)
        self.assertEqual(self.zenith(work.root, "arc", "--new")[0], 2, "上書きしない")
        code, text = self.zenith(self.work(dict(BOOK, rows=BOOK["rows"][:-1])).root, "arc")
        self.assertEqual(code, 0, "警告では、終了コードを変えない")
        self.assertIn("1冊の節目が、計画に無い：払った代償の見える日常", text)
        self.assertIn("気になる所は無い", self.zenith(self.work(BOOK).root, "arc")[1])

    def test_the_architect_sees_the_plan_before_writing(self):
        work = self.work(dict(BOOK, rows=BOOK["rows"][:-1]))
        asked = tickets.architect(work, "arc")
        self.assertIn("いまの計画の、気になる所", asked)
        self.assertIn("**型は約束ではない。**", asked)
        self.assertIn("【断れない事情】", tickets.architect(work, "card"))
        self.assertEqual(flow.overview(work)["構成"], ["1冊の節目が、計画に無い：払った代償の見える日常"])
        self.assertEqual(self.zenith(work.root, "ticket", "architect", "arc")[0], 0)

    def test_a_broken_plan_does_not_stop_the_work(self):
        work = self.work(dict(BOOK, kind="novel"))
        self.assertIn("読めない", flow.overview(work)["構成"][0])
        self.assertIn("読めない", tickets.architect(work, "card"))

    def test_a_finished_scene_is_never_held_back(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        shutil.copytree(ROOT / "examples/lost-property", Path(box.name) / "w")
        work = Work(Path(box.name) / "w")
        before = flow.scene_step(work, work.card("c01s1"))
        save(work.root / "arc.json", dict(kind="book", rows=[dict(at=1, chars=90000, what="何も起きない")]))
        self.assertEqual(flow.scene_step(Work(work.root), work.card("c01s1")), before)


if __name__ == "__main__":
    unittest.main()
