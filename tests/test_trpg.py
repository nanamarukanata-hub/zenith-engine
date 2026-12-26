"""卓上ゲーム。わざと壊した設定は止め、正しい設定は通す。書き出した駒と紙の中身を確かめる。"""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/zenith-engine/scripts"))
SPEC = importlib.util.spec_from_file_location("trpg_bench", ROOT / "evals/trpg/run.py")
bench = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bench)

from zenith_engine import cli  # noqa: E402
from zenith_engine.base import ZenithError  # noqa: E402
from zenith_engine.trpg.check import inspect as check  # noqa: E402
from zenith_engine.trpg.dice import command, head  # noqa: E402
from zenith_engine.trpg.out import piece  # noqa: E402
from zenith_engine.trpg.table import Table  # noqa: E402

DOC = json.loads((ROOT / "evals/trpg/cases.json").read_text(encoding="utf-8"))
# 「六時十五分」が朝とも夕方とも読める問題。見逃しのまま数えている。
OPEN = {"b-x16"}
# ココフォリアの Clipboard API が受け取る項目と型（https://docs.ccfolia.com/developer-api/clipboard-api v1.19.0）
SHAPE = dict(name=str, memo=str, initiative=(int, float), externalUrl=str, status=list, params=list, secret=bool, color=str, commands=str)


class Base(unittest.TestCase):
    def table(self, *edits, world="a"):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        return Table(bench.base.build(bench.base.edited(DOC["worlds"][world], edits), Path(box.name), False))

    def zenith(self, root, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = cli.main(["--work", str(root), *args])
        return code, out.getvalue()


class Cases(Base):
    def test_every_case(self):
        for case in DOC["cases"]:
            with self.subTest(case["id"]):
                rules = [r for r, _ in bench.run(case, DOC["worlds"])]
                if case["id"] in OPEN or not case["want"]:
                    self.assertEqual(rules, [])
                else:
                    self.assertIn(case["want"], rules)

    def test_spelling_mistakes_stop_the_load(self):
        for path, value, word in (("goal", ["nothing"], "正本に無い事実"), ("system", "Nope", "roll に書く"), ("clues/0/at", "moon", "spots"), ("clues/1/who", "ghost", "正本に無い人物"),
                                  ("clues/1/fail", "x", "roll のある"), ("start", "D1", "時刻まで"), ("pieces/0/who", "kuga", "どちらか"), ("pieces/0/skills", {"目 星": 1}, "空き"),
                                  ("handouts/1/knows", ["keys"], "思い違え"), ("players", [4, 2], "下限"), ("extra", 1, "extra")):
            with self.subTest(path), self.assertRaisesRegex(ZenithError, word):
                self.table(["trpg.json", path, value])


    def test_a_level_the_system_does_not_have(self):
        found = check(self.table(["trpg.json", "clues/5/roll/level", "impossible"]))["findings"]
        self.assertEqual([f["rule"] for f in found], ["roll_level"])


class Dice(unittest.TestCase):
    """期待の字面は、本物の BCDice に通して確かめた物（evals/trpg/dice.rb）。"""

    def test_forms(self):
        for args, want in ((("Cthulhu7th", None, "目星"), "CC<={目星} 【目星】"), (("Cthulhu7th", None, "目星", None, "hard"), "CC<={目星}h 【目星】"),
                           (("SwordWorld2.5", None, "探索", 12), "2D6+{探索}>=12 【探索】"), (("SwordWorld2.5", None, "探索"), "2D6+{探索} 【探索】"),
                           (("Emoklore", None, "観察", None, None, 2), "2DM<={観察} 【観察】"), (("Other", "1D20+{v}>={t}", "力", 15), "1D20+{力}>=15 【力】")):
            self.assertEqual(command(*args), want)

    def test_lines_that_only_look_like_rolls(self):
        for line in ("三人で行こう【小声】", "HP は残り3だ", "OK、行こう", "……", "SAN"):
            self.assertIsNone(head(line), line)
        self.assertEqual(head("ＣＣ＜＝５０【幸運】")["fixed"], "CC<=50 【幸運】")
        self.assertTrue(head("s1D100<={強度}*10 【嵐】")["fine"])


class Output(Base):
    def test_pieces_fit_the_clipboard_format(self):
        t = self.table()
        for key in t.pieces:
            doc = json.loads(json.dumps(piece(t, key), ensure_ascii=False))
            self.assertEqual((doc["kind"], set(doc)), ("character", {"kind", "data"}))
            for name, value in doc["data"].items():
                self.assertIsInstance(value, SHAPE[name], name)
            for row in doc["data"]["status"]:
                self.assertEqual({k: type(v) for k, v in row.items()}, dict(label=str, value=int, max=int))
            for row in doc["data"]["params"]:
                self.assertEqual({k: type(v) for k, v in row.items()}, dict(label=str, value=str))
        self.assertEqual(piece(t, "p1")["data"]["status"][2], dict(label="SAN", value=55, max=99))
        self.assertIs(piece(t, "p-kuga")["data"]["secret"], True)

    def test_secrets_go_only_to_the_right_paper(self):
        t = self.table()
        code, text = self.zenith(t.work.root, "trpg", "out")
        self.assertEqual(code, 0, text)
        out = t.work.root / "out/trpg"
        read = lambda name: (out / name).read_text(encoding="utf-8")  # noqa: E731
        for name in ("players.md", "read-aloud.md", "secret/HO2.md", "piece/p1.json", "piece/p-chiyo.json"):
            self.assertNotRegex(read(name), "刺したのは久我|借用書|金を借り|綱を切った", name)
        self.assertIn("金を借りている", read("secret/HO1.md"))
        self.assertNotIn("刺したのは", read("secret/HO1.md"))
        for word in ("三好を刺したのは久我である。", "`CC<={図書館}h 【図書館】`", "失敗したら：半時間", "嘘。刺したことを隠す", "本当は、書斎の鍵は二本ある。", "c-key（判定）、c-chiyo"):
            self.assertIn(word, read("keeper.md"))

    def test_nothing_is_written_while_an_error_remains(self):
        t = self.table(["trpg.json", "intro", "久我が刺した。"])
        code, text = self.zenith(t.work.root, "trpg", "out")
        self.assertEqual((code, (t.work.root / "out").exists()), (2, False), text)
        self.assertIn("まだ渡してはいけない秘密", text)
        self.assertEqual(self.zenith(t.work.root, "trpg", "check")[0], 1)

    def test_a_new_work_gets_a_sample_and_the_example_passes(self):
        t = self.table()
        (t.work.root / "trpg.json").unlink()
        self.assertEqual(self.zenith(t.work.root, "trpg", "new")[0], 0)
        self.assertEqual(self.zenith(t.work.root, "trpg", "new")[0], 2)
        self.assertEqual(self.zenith(t.work.root, "trpg", "check")[0], 2, "ひな形のままでは、通らない")
        code, text = self.zenith(ROOT / "examples/tide-inn", "trpg", "check")
        self.assertEqual(code, 0, text)


if __name__ == "__main__":
    unittest.main()
