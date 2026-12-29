"""漫画のネーム：座標、検査、書き出し、コマンド。"""
import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "skills/zenith-engine/scripts"), str(ROOT)]
from evals.manga import run as score  # noqa: E402
from zenith_engine.base import ZenithError, load, save, write_text  # noqa: E402
from zenith_engine.check import rating  # noqa: E402
from zenith_engine.cli import main  # noqa: E402
from zenith_engine.manga import book, check, out, page  # noqa: E402
from zenith_engine.store import Work, create  # noqa: E402
from zenith_engine.store.commit import put  # noqa: E402

SHOP = score.NAMES["shop"]


def cli(*args):
    with contextlib.redirect_stdout(io.StringIO()) as o, contextlib.redirect_stderr(io.StringIO()) as e:
        return main([*args]), o.getvalue() + e.getvalue()


class Name(unittest.TestCase):
    def test_measure(self):
        """name_hook name_spoiled name_unsolved name_crowded name_echo name_same_cut name_lost_place name_lost_line name_wrong_speaker name_flat"""
        with contextlib.redirect_stdout(io.StringIO()):
            hit, n, false, bad, tight, _ = score.main(quiet=True, count=40)
        self.assertGreaterEqual(hit / n, .9)
        self.assertEqual((false, bad, tight), (0, 0, 0))

    def test_five_people_in_one_panel(self):
        """人物が5人のコマは、止まらずに、直す所として返る。"""
        doc = copy.deepcopy(SHOP["name"])
        doc["pages"][0]["panels"][0]["who"] = [dict(name=w, cut="bust") for w in "甲乙丙丁戊"]
        found, _ = check.report(doc, SHOP["source"])
        self.assertTrue([f for f in found if f["rule"] == "name_crowded" and "5人" in f["detail"]])

    def test_reading_order_and_sizes(self):
        """右から左、上から下。大きいと書いたコマは、小さいコマより広い。"""
        for row, done in zip(book.read(SHOP["name"]), page.lay(book.read(SHOP["name"]))):
            for a, b in zip(done, done[1:]):
                self.assertTrue(b["x"] + b["w"] <= a["x"] + 6 or b["y"] >= a["y"] + a["h"])
            area = {}
            for p, c in zip(row, done):
                area.setdefault(p["size"], []).append(c["w"] * c["h"])
            if "big" in area and "small" in area:
                self.assertGreater(min(area["big"]), max(area["small"]))

    def test_folding_keeps_the_text(self):
        for text in ("荷運びは、落ちる場所を先に読むんだよ", "……え？　待って、それって——", "1024号室のカーテンレール"):
            for count in range(1, 6):
                got = page.fold(text, count)
                if got:
                    self.assertEqual("".join(got[1]), text)
                    self.assertFalse([k for k in got[1][1:] if k[0] in page.HEAD])

    def test_a_panel_that_cannot_hold_its_words(self):
        doc = copy.deepcopy(SHOP["name"])
        doc["pages"][1]["panels"] = [dict(size="small", show="四人が並ぶ", place="質屋の中", back=1, who=[dict(name=w, cut="face") for w in "甲乙丙丁"],
                                          says=[dict(who=w, text="ここから先は、ひと言も聞きもらすなよ、いいか、二度は言わないからな、よく聞け") for w in "甲乙丙丁"]) for _ in range(6)]
        with mock.patch.multiple(check, SHEET=9999, PANEL=999):
            found, laid = check.report(doc)
        self.assertTrue(laid is None)
        self.assertIn("name_tight", {f["rule"] for f in found})

    def test_answers_that_cannot_be_read(self):
        good = dict(size="mid", show="戸が開く")
        for bad in ({}, {"pages": []}, {"pages": [{"panels": []}]}, *({"pages": [{"panels": [{**good, **k}]}]} for k in (
                dict(size="huge"), dict(back=5), dict(says=[dict(text="誰の声")]), dict(who=[dict(name="ミオ", cut="顔")]), dict(who=[dict(name="ミオ", cut="face")] * 2), dict(x=10)))):
            with self.assertRaises(ZenithError):
                book.read(bad)

    def test_yaml_and_html_are_safe_text(self):
        doc = copy.deepcopy(SHOP["name"])
        doc["title"] = 'a: "b" #<script>'
        doc["pages"][0]["panels"][0]["show"] = '<img src=x onerror="alert(1)">: - 改\n行'
        pages = book.read(doc)
        laid = page.lay(pages)
        text = out.omny(doc["title"], pages, laid)
        self.assertIn('title: "a: \\"b\\" #<script>"', text)
        self.assertNotIn("\n行", text)
        for tag in ("<script", "<img"):
            self.assertNotIn(tag, out.html(doc["title"], pages, laid))


class Command(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.box = Path(box.name)
        write_text(self.box / "話.txt", SHOP["source"])
        write_text(self.box / "a.json", json.dumps(SHOP["name"], ensure_ascii=False))

    def test_outside_a_work(self):
        code, ask = cli("manga", str(self.box / "話.txt"), "--pages", "4")
        self.assertEqual(code, 0)
        self.assertIn("4頁ちょうど", ask)
        self.assertIn("これを預かってくれ", ask)
        code, said = cli("--json", "manga", str(self.box / "話.txt"), "--apply", str(self.box / "a.json"))
        self.assertEqual((code, "読み直す所\": \"なし" in said), (0, True), said)
        self.assertIn("schema_version: 10.31", (self.box / "話.omny.yaml").read_text(encoding="utf-8"))
        self.assertIn("<svg", (self.box / "話.name.html").read_text(encoding="utf-8"))
        self.assertEqual(cli("manga", str(self.box / "無い.txt"))[0], 2)

    def test_inside_a_work(self):
        """一人称、呼び方、伏せた事実、年齢の関門は、小説と同じ規則で見る。"""
        root = create(self.box / "w", "見本")
        save(root / "canon/a.json", {"people": {"mio": dict(name="ミオ", self=["わたし"], calls={"boy": "坊や"}), "boy": dict(name="少年", self=["おれ"])},
                                     "facts": [dict(id="f1", text="時計を渡したのは双子の叔父だ", secret=dict(words=["双子", "叔父"], cover="男の顔は見えない"), known=[])]})
        save(root / "plan/s.json", dict(id="s", at=[1, 1], pov="mio", cast=["mio", "boy"], goal="時計を受け取る", stop="ホーム", beats=[dict(id="x", who="mio", do="時計を受け取る")]))
        work = Work(root)
        put(work, "s", SHOP["source"])
        doc = copy.deepcopy(SHOP["name"])
        doc["pages"][1]["panels"][3]["says"].append(dict(who="ミオ", text="俺に渡せと言ったのは、双子の叔父さんか"))
        found, _ = check.report(doc, SHOP["source"], work, work.card("s"))
        self.assertLessEqual({"self_mismatch", "secret_word"}, {f["rule"] for f in found})
        self.assertEqual({f["where"] for f in found if f["rule"] == "self_mismatch"}, {"2頁4コマ"})
        self.assertNotIn("範囲", cli("--work", str(root), "manga", "s")[1])
        with mock.patch.object(rating, "OPEN", rating.re.compile("ホーム")):
            code, said = cli("--json", "--work", str(root), "manga", "s", "--apply", str(self.box / "a.json"))
        self.assertIn("性的な場面に出せない", said)
        self.assertFalse((root / "plan/manga").exists())
        self.assertEqual(cli("--json", "--work", str(root), "manga", "s", "--apply", str(self.box / "a.json"))[0], 0)
        self.assertTrue((root / "plan/manga/s.name.html").is_file())
        self.assertEqual(len(load(root / "plan/s.json")["beats"]), 1)


if __name__ == "__main__":
    unittest.main()
