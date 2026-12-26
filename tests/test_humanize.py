"""人が書いた文章に戻す直し。守る物を壊した直しは捨て、正しい直しは通す。"""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/zenith-engine/scripts"))
from zenith_engine import cli  # noqa: E402
from zenith_engine.base import save  # noqa: E402
from zenith_engine.check import style  # noqa: E402
from zenith_engine.direct import humanize  # noqa: E402
from zenith_engine.lang.text import Page  # noqa: E402
from zenith_engine.store import Work, create  # noqa: E402
from zenith_engine.store.commit import drafts, put  # noqa: E402

DATA = json.loads((ROOT / "tests/data/humanize.json").read_text(encoding="utf-8"))
BASE = dict(novel=DATA["novel"], game=DATA["game"], lost=(ROOT / "examples/lost-property/accepted/c01s1.txt").read_text(encoding="utf-8"),
            four=(ROOT / "examples/four-minutes/accepted/c01s1.txt").read_text(encoding="utf-8"))


def rules(text):
    return [f["rule"] for f in style.check(Page(text))]


class Guard(unittest.TestCase):
    def test_every_good_edit_passes_and_every_broken_one_is_refused(self):
        for case in DATA["cases"]:
            with self.subTest(case["id"]):
                body = BASE[case["base"]]
                after, done, refused = humanize.apply(body, dict(patches=case["patches"]), case["base"] in ("game", "four"))
                if case["ok"]:
                    self.assertEqual((len(done), refused), (len(case["patches"]), []))
                    self.assertNotEqual(after, body)
                else:
                    self.assertEqual((after, done), (body, []))
                    self.assertIn(case["why"], "／".join(w for r in refused for w in r["why"]))

    def test_one_bad_edit_does_not_stop_the_others(self):
        good, bad = (next(c for c in DATA["cases"] if c["id"] == i)["patches"][0] for i in ("g03", "b13"))
        after, done, refused = humanize.apply(BASE["novel"], dict(patches=[good, bad]))
        self.assertEqual((len(done), len(refused)), (1, 1))
        self.assertNotIn("苛立ち", after)
        self.assertIn("鍵は七本あった", after)

    def test_edits_that_cannot_be_placed(self):
        for row in (dict(line=99, text="あ"), dict(line="2", text="あ"), dict(line=2), dict(line=4, to=2, text="あ"), dict(line=3, text="「誰か入ったのか」")):
            _, done, refused = humanize.apply(BASE["novel"], dict(patches=[row]))
            self.assertEqual((done, len(refused)), ([], 1), row)
        _, done, refused = humanize.apply(BASE["novel"], dict(patches=[dict(line=15, text="　また閉じた。"), dict(line=13, to=16, text="　篠田は手帳を開いて書き、閉じて、顔を上げた。")]))
        self.assertIn("重なっている", refused[0]["why"][0])
        self.assertEqual(humanize.apply(BASE["novel"], dict(patches=[])), (BASE["novel"], [], []))

    def test_a_turned_denial_is_shown_to_the_reader(self):
        _, done, _ = humanize.apply("　橋には誰もいなかった。\n　川は速かった。\n", dict(patches=[dict(line=1, text="　橋には誰かがいた。")]))
        self.assertIn("打ち消し", done[0]["読み直す"])

    def test_words_the_author_wants_kept(self):
        body = "　父は銀杏を拾って、袋に入れた。それから帰った。\n　戸を閉めた。\n"
        row = dict(patches=[dict(line=1, text="　父は拾って、袋に入れた。それから帰った。")])
        self.assertTrue(humanize.apply(body, row)[1])
        self.assertFalse(humanize.apply(body, row, keep=["銀杏"])[1])


class ShortRun(unittest.TestCase):
    def test_three_short_sentences_in_a_row(self):
        self.assertIn("short_run", rules("　戸を開けた。暗い。寒い。誰もいない。\n"))
        self.assertNotIn("short_run", rules("　戸を開けた。暗い。奥の棚で、何かが動く音がした。寒い。\n"))
        self.assertNotIn("short_run", rules("　暗い。\n「誰だ」\n　寒い。\n「俺だ」\n　狭い。\n"))

    def test_it_is_only_a_note(self):
        self.assertEqual({f["severity"] for f in style.check(Page("　暗い。寒い。狭い。\n")) if f["rule"] == "short_run"}, {"note"})


class Command(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.root = Path(box.name)

    def run_(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = cli.main([str(a) for a in args])
        return code, out.getvalue()

    def test_a_file_outside_any_work(self):
        draft, answer, like = self.root / "稿.txt", self.root / "直し.json", self.root / "見本.txt"
        draft.write_text(DATA["novel"], encoding="utf-8")
        like.write_text("　これは見本の文章である。", encoding="utf-8")
        code, text = self.run_("humanize", draft, "--like", like)
        self.assertEqual(code, 0, text)
        for word in ("守る物", "直す型", "これは見本の文章である", "1行目：短い文が3つ以上続く", "12: 「昨日"):
            self.assertIn(word, text)
        answer.write_text("直しました。\n```json\n" + json.dumps(dict(patches=[dict(line=4, text="　篠田は帽子を脱いで、額の汗を拭いた。")]), ensure_ascii=False) + "\n```", encoding="utf-8")
        answer = answer.rename(self.root / "直し.txt")
        code, text = self.run_("humanize", draft, "--apply", answer)
        self.assertEqual(code, 0, text)
        self.assertEqual(draft.read_text(encoding="utf-8"), DATA["novel"], "元の稿は変えない")
        self.assertNotIn("苛立ち", (self.root / "稿.humanized.txt").read_text(encoding="utf-8"))
        self.assertNotEqual(self.run_("humanize", draft, "--apply", answer, "--out", draft)[0], 0)
        self.assertNotEqual(self.run_("humanize", self.root / "無い.txt")[0], 0)

    def test_a_scene_of_a_work_gets_a_new_draft_and_the_full_check(self):
        work = self.root / "w"
        create(work, "倉庫")
        save(work / "canon/a.json", {"people": {"s": {"name": "篠田"}, "m": {"name": "水島"}}})
        save(work / "plan/c01s1.json", {"id": "c01s1", "at": "1.1", "pov": "s", "cast": ["s", "m"], "goal": "鍵を数える", "stop": "鍵をしまう", "beats": [{"id": "b1", "who": "s", "do": "鍵を受け取る", "mark": "受け取った"}]})
        put(Work(work), "c01s1", DATA["novel"])
        self.assertIn("直す型", self.run_("--work", work, "humanize", "c01s1")[1])
        answer = self.root / "a.json"
        rows = [dict(line=4, text="　篠田は帽子を脱いで、額の汗を拭いた。"), dict(line=8, text="　篠田は鍵を一本ずつ確かめた。指は、六本目で止まった。")]
        save(answer, dict(patches=rows))
        code, text = self.run_("--work", work, "humanize", "c01s1", "--apply", answer)
        self.assertEqual(code, 0, text)
        past = drafts(Work(work), "c01s1")
        self.assertEqual(len(past), 2)
        body = past[-1].read_text(encoding="utf-8")
        self.assertNotIn("苛立ち", body)
        self.assertIn("鍵を受け取った", body, "約束した行動を消す直しは捨てる")


if __name__ == "__main__":
    unittest.main()
