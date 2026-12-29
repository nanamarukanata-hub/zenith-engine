"""筋の選び方：弱い案を落とす、作り直しを頼む、続きから進む、決めた筋がカードと本文の票に載る。"""
import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "skills/zenith-engine/scripts"), str(ROOT)]
from evals.plot import run as score  # noqa: E402
from zenith_engine.base import ZenithError, save, write_text  # noqa: E402
from zenith_engine.cli import main  # noqa: E402
from zenith_engine.direct import tickets  # noqa: E402
from zenith_engine.plot import book, forge  # noqa: E402
from zenith_engine.store import Work, create  # noqa: E402

CASES = {c["id"]: c for c in json.loads((ROOT / "evals/plot/cases.json").read_text(encoding="utf-8"))}
OBVIOUS = ["幼い妹が真犯人だった", "すべて夢の中の出来事だった", "隕石を二人の合体魔法で砕く"]


def doc(*names, kind="battle"):
    return dict(kind=kind, obvious=OBVIOUS, plans=[dict(copy.deepcopy(CASES[n]["plan"]), id=n.replace("-", "")) for n in names])


def crack(*keys, **rows):
    return dict(plans={k: dict(guessed="", holes=[], lost=[]) | rows.get(k, {}) for k in keys}, order=list(keys))


class Checks(unittest.TestCase):
    def test_planted_flaws(self):
        with contextlib.redirect_stdout(io.StringIO()):
            hit, n, more, wrong = score.main()
        self.assertEqual((hit, more, wrong), (n, 0, 0))

    def test_same_ideas_and_too_few(self):
        two = doc("yard", "locker")
        two["plans"].append(dict(copy.deepcopy(two["plans"][0]), id="again"))
        two["obvious"][0:1] = ["皿はおとりで壁そのものが鏡だった。暗い庭で格子を叩く"]
        found = book.inspect(two)
        self.assertEqual({f["rule"] for f in found[""]}, {"few_plans"})
        self.assertIn("twins", {f["rule"] for f in found["again"]})
        self.assertIn("obvious", {f["rule"] for f in found["yard"]})

    def test_bad_shapes(self):
        for change in (lambda d: d["plans"][0].pop("end"), lambda d: d["plans"][0]["steps"][2].update(stops=3), lambda d: d["plans"][1].update(id="yard"), lambda d: d["plans"][0].update(mood="明るい")):
            bad = doc("yard", "locker")
            change(bad)
            with self.assertRaises(ZenithError):
                book.read(bad)


class Stages(unittest.TestCase):
    def setUp(self):
        self.box = tempfile.TemporaryDirectory()
        self.addCleanup(self.box.cleanup)
        self.at = Path(self.box.name) / "duel"
        self.made = forge.start(self.at, "決闘の話")

    def step(self, reply):
        ticket, answer = self.made.files(self.made.stage())
        write_text(answer, reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False))
        return self.made.move()

    def test_whole_way(self):
        good = ("yard", "locker", "soup", "relay")
        self.assertIn("plans.md", self.made.move()["ticket"])
        self.step(doc(*good))
        asked = self.made.ticket("guess")
        # 当てる役には、外れ方も、答えになる物の印も、題材の要約も見せない。
        for word in ("壁そのものが鏡", "見せておく", "ところが", "払う物", "話："):
            self.assertNotIn(word, asked)
        self.step({"guesses": {k: ["勝つ", "負ける", "逃げる"] for k in good}})
        self.assertIn("前半だけを読んだ人の予想：勝つ", self.made.ticket("crack"))
        out = self.step(crack("soup", "yard", "relay", "locker", soup={"guessed": "弟が合図を送っていた"}, yard={"lost": ["灯の向き"], "holes": [{"step": 3, "who": "所長", "move": "撃つ", "breaks": False}]}))
        self.assertEqual(out["taken"][0]["決めた筋"], "yard")
        ask = self.made.ticket("write")
        for word in ("決闘の話", "壁そのものが鏡", "戦いの場面", "灯の向き"):
            self.assertIn(word, ask)
        body = "　灯が来る。俺は走った。\n" * 30 + "「頼むから勝たないでくれ」\n　男は、皿おき出した。\n"
        self.step(body)
        self.assertNotIn("短い文が続いている", self.made.ticket("proof"))
        out = self.step({"fixes": [{"quote": "勝たないでくれ", "text": "勝ってくれ", "why": "逆"}, {"quote": "皿おき出した", "text": "皿を出した", "why": "脱字"}, {"quote": "灯が来る", "text": "灯は来ない", "why": "2か所以上"},
                                   {"quote": "「頼むから", "text": "「" + "長い書き直し" * 9, "why": "好み"}]})
        text = (self.at / "final.txt").read_text(encoding="utf-8")
        self.assertIn("頼むから勝ってくれ", text)
        self.assertIn("皿を出した", text)
        self.assertEqual(len(out["taken"][0]["当てなかった直し"]), 2)
        self.assertIsNone(self.made.stage())

    def test_redo_then_the_least_broken(self):
        bad = [f"yard-{n}" for n in (1, 2, 11)] + ["locker"]
        self.made.move()
        self.assertEqual(self.step(doc(*bad))["次"], "案を出す")
        asked = self.made.ticket("plans")
        self.assertIn("残す案：locker", asked)
        self.assertIn("yard11：相手が、主人公の手を一度もつぶしていない", asked)
        again = doc("soup", "relay")
        self.assertEqual(self.step(again)["次"], "結末を当てる")
        self.step({"guesses": {k: ["勝つ"] for k in ("locker", "soup", "relay")}})
        hole = {"holes": [{"step": 1, "who": "弟", "move": "先に言う", "breaks": True}]}
        out = self.step(crack("soup", "relay", "locker", soup=hole, relay={**hole, "guessed": "煙"}, locker=hole))
        # 2回目でも全部つぶれたら、穴の少ない案を、穴を付けて渡す。
        self.assertEqual(out["taken"][0]["決めた筋"], "soup")
        self.assertIn("先に言う", out["taken"][0]["残っている穴"][0])
        self.assertEqual(self.made.pick("relay")["決めた筋"], "relay")

    def test_bad_reply_is_put_aside(self):
        self.made.move()
        out = self.step("案は、ありません")
        self.assertTrue(out["errors"])
        self.assertEqual(self.made.stage(), "plans")
        self.assertTrue(list(self.at.glob("*.rejected")))

    def test_model_runs_every_stage(self):
        good, reply = ("yard", "locker", "soup", "relay"), Path(self.box.name) / "reply.py"
        rows = {"筋の案を出す": doc(*good, kind="plain"), "結末を当てる": {"guesses": {k: ["勝つ"] for k in good}}, "筋をつぶす": crack(*good), "読み直す": {"fixes": []}}
        write_text(reply, "import sys, json\nrows = json.loads(" + repr(json.dumps(rows, ensure_ascii=False)) + ")\nhead = sys.stdin.readline().strip('# \\n')\nprint(json.dumps(rows[head], ensure_ascii=False) if head in rows else '　橋が無い。' * 60)\n")
        with contextlib.redirect_stdout(io.StringIO()) as shown, contextlib.redirect_stderr(io.StringIO()):
            code = main(["--json", "plot", str(self.at), "--max-calls", "9", "--via", "command", "--command", f"{sys.executable} -I -X utf8 {reply}"])
        out = json.loads(shown.getvalue())
        self.assertEqual((code, out["呼んだ回数"]), (0, 5), out)
        self.assertTrue((self.at / "final.txt").is_file())


class InsideWork(unittest.TestCase):
    def test_the_card_takes_the_plot(self):
        with tempfile.TemporaryDirectory() as box:
            root = create(Path(box) / "w", "見本")
            save(root / "canon/all.json", {"people": {"n27": {"name": "二十七番"}, "head": {"name": "所長"}}})
            made = forge.start(root / "plan/plots/yard", "脱獄の話", Work(root))
            self.assertIn("所長", made.ticket("plans"))
            made.keep_plans(json.dumps(doc("yard", "locker", "soup", "relay"), ensure_ascii=False))
            made.keep_guess(json.dumps({"guesses": {k: ["勝つ"] for k in made.shuffled()}}))
            made.keep_crack(json.dumps(crack("yard", "locker", "soup", "relay")))
            self.assertIsNone(made.stage())
            asked = tickets.architect(Work(root), "card")
            self.assertIn("まだ書いていない段：1・2・3・4・5・6・7", asked)
            self.assertNotIn("先に案を6つ出して選び", asked)
            card = dict(id="c01s1", at=[1, 1], pov="n27", cast=["n27", "head"], goal="渡る", stop="止まる", kind="battle", plot=dict(id="yard", steps=[1, 2, 3]), beats=[dict(id="a", who="n27", do="走る")])
            save(root / "plan/c01s1.json", card)
            self.assertIn("まだ書いていない段：4・5・6・7", tickets.architect(Work(root), "card"))
            save(root / "plan/c01s1.json", dict(card, plot=dict(id="yard", steps=[1, 2, 3, 4, 5, 6, 7])))
            self.assertIn("先に案を6つ出して選び", tickets.architect(Work(root), "card"))
            save(root / "plan/c01s1.json", dict(card, plot=dict(id="yard", steps=[])))
            with self.assertRaises(ZenithError):
                Work(root).cards  # noqa: B018


if __name__ == "__main__":
    unittest.main()
