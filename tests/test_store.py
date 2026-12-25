import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/zenith-engine/scripts"))
from zenith_engine.base import ZenithError, load, save  # noqa: E402
from zenith_engine.cli import main  # noqa: E402
from zenith_engine.store import View, Work, create, fold  # noqa: E402
from zenith_engine.store.commit import accept, adopt, drifted, put, retcon, revoke, tampered  # noqa: E402
from zenith_engine.store.threads import audit  # noqa: E402
from zenith_engine.store.timeline import moment, place  # noqa: E402


def cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.root = Path(self._dir.name) / "w"
        create(self.root, "試し", branches={"rescue": {"from": "main", "at": [6, 1]}})
        save(self.root / "canon/a.json", {
            "people": {"a": {"name": "朝倉", "start": {"place": "港"}}, "b": {"name": "番場"}, "c": {"name": "千秋"}},
            "stock": {"key": {"name": "鍵", "count": 3}}})
        save(self.root / "canon/b.json", {
            "facts": [{"id": "sea", "text": "海は冬も凍らない。"},
                      {"id": "killer", "text": "犯人は番場だ。", "known": ["b"], "secret": {"words": ["犯人は番場"]}},
                      {"id": "letter", "text": "手紙は偽物だ。", "known": ["c"], "secret": {"words": ["偽物"]}}],
            "threads": [{"id": "watch", "kind": "clue", "text": "止まった時計", "word": "時計"},
                        {"id": "vow", "kind": "promise", "text": "帰る約束", "due": 5}]})
        self.work = Work(self.root)

    def event(self, key, at, changes, **kw):
        self.work.journal.add("import", key, at=at, changes=changes, **kw)

    def card(self, key="s", **kw):
        doc = {"id": key, "at": [3, 1], "pov": "a", "cast": ["a", "b"], "goal": "鍵を渡す", "stop": "扉が閉まる",
               "beats": [{"id": "b1", "who": "a", "do": "鍵を渡す", "mark": "鍵を渡した", "spend": {"key": 1}}], **kw}
        save(self.root / f"plan/{key}.json", doc)
        self.work = Work(self.root)
        return self.work.card(key)


class Folding(Base):
    def test_twelve_chapters_any_point(self):
        for n in range(1, 13):
            self.event(f"e{n}", [n, 1], [{"set": "a.place", "to": f"町{n}", "was": "港" if n == 1 else f"町{n - 1}"},
                                         *([{"know": "killer", "who": ["a", "reader"]}] if n == 7 else []),
                                         *([{"stock": "key", "by": -1}] if n in (4, 8) else [])])
        for n in range(1, 13):
            s = fold(self.work, [n, 2])
            self.assertEqual(s.of("a")["place"], f"町{n}")
            self.assertEqual("killer" in s.knows["a"], n >= 7)
            self.assertEqual("killer" in s.reader, n >= 7)
            self.assertNotIn("killer", s.knows["c"])
            self.assertEqual(s.stock["key"], 3 - (n >= 4) - (n >= 8))
            self.assertEqual(s.issues, [])
        self.assertEqual(fold(self.work, 1).of("a")["place"], "港")

    def test_flashback_keeps_reader_and_people_apart(self):
        """8章で読ませる過去の場面。千秋は昔から知るが、読者は8章まで知らない。"""
        self.event("now", [3, 1], [], time="D30")
        self.event("past", [8, 1], [{"know": "killer", "who": ["c", "reader"]}], time="D2")
        s = fold(self.work, [4, 1], "D31")
        self.assertIn("killer", s.knows["c"])
        self.assertNotIn("killer", s.reader)
        self.assertIn("killer", fold(self.work, [9, 1], "D31").reader)
        self.assertNotIn("killer", fold(self.work, [9, 1], "D1").knows["c"])

    def test_branch_inherits_until_the_fork(self):
        self.event("m5", [5, 1], [{"set": "a.place", "to": "灯台"}])
        self.event("m7", [7, 1], [{"set": "a.place", "to": "本土"}])
        self.event("r7", [7, 1], [{"set": "a.place", "to": "船"}], branch="rescue")
        self.assertEqual(fold(self.work, [8, 1]).of("a")["place"], "本土")
        self.assertEqual(fold(self.work, [8, 1], branch="rescue").of("a")["place"], "船")
        self.assertEqual(fold(self.work, [6, 1], branch="rescue").of("a")["place"], "灯台")

    def test_conflicts_are_reported_not_hidden(self):
        self.event("x", [1, 1], [{"set": "a.place", "to": "山", "was": "川"}, {"stock": "key", "by": -5}, {"thread": "vow", "act": "pay"}])
        self.assertEqual({i["rule"] for i in fold(self.work).issues}, {"state_conflict", "stock_over", "paid_before_planted"})

    def test_later_accept_replaces_the_scene(self):
        self.event("e", [1, 1], [{"set": "a.place", "to": "山"}])
        self.event("e", [1, 1], [{"set": "a.place", "to": "谷"}])
        self.assertEqual(fold(self.work).of("a")["place"], "谷")

    def test_retcon_needs_no_scene(self):
        retcon(self.work, "fix1", [2, 1], [{"set": "a.eye", "to": "灰"}], "1章の描写に合わせる")
        self.assertEqual(fold(self.work).of("a")["eye"], "灰")

    def test_thousand_events_under_two_seconds(self):
        rows = [json.dumps({"n": 1})]
        del rows
        for n in range(1, 1001):
            self.event(f"e{n}", [n // 20 + 1, n % 20 + 1], [{"set": f"a.s{n % 40}", "to": n}, {"know": "killer", "who": ["reader"]}])
        start = time.perf_counter()
        s = fold(Work(self.root), [52, 1])
        self.assertLess(time.perf_counter() - start, 2)
        self.assertEqual(s.slots["a.s0"]["value"], 1000)


class Books(Base):
    def test_journal_is_append_only(self):
        self.event("e1", [1, 1], [])
        self.event("e2", [2, 1], [])
        path = self.root / "journal.jsonl"
        self.assertIsNone(Work(self.root).journal.broken)
        path.write_text(path.read_text(encoding="utf-8").replace("[1,1]", "[1,9]"), encoding="utf-8")
        work = Work(self.root)
        self.assertEqual(work.journal.broken, 2)
        with self.assertRaisesRegex(ZenithError, "鎖"):
            work.journal.add("import", "e3", at=[3, 1])

    def test_typos_and_duplicates_are_refused(self):
        save(self.root / "canon/c.json", {"facts": [{"id": "sea", "text": "別の海"}]})
        with self.assertRaisesRegex(ZenithError, "2つある"):
            Work(self.root)
        save(self.root / "canon/c.json", {"facts": [{"id": "x", "text": "あ", "knwon": ["a"]}]})
        with self.assertRaisesRegex(ZenithError, "knwon"):
            Work(self.root)
        save(self.root / "canon/c.json", {"people": {"d": {"name": "土井", "calls": {"zz": "先生"}}}})
        with self.assertRaisesRegex(ZenithError, "calls"):
            Work(self.root)

    def test_times(self):
        self.assertLess(moment("D12 9:00"), moment("D12 16:40"))
        self.assertLess(moment("1923-08-31"), moment("1923-09-01 11:58"))
        self.assertEqual(place("3.2"), place([3, 2]))
        self.assertEqual(place("c03s2"), (3, 2))
        for bad in ("第3章", [1], "D12 16:99"):
            with self.assertRaises(ZenithError):
                (moment if bad == "D12 16:99" else place)(bad)
        self.event("d1", [1, 1], [], time="D1")
        self.event("d2", [2, 1], [], time="1923-09-01")
        with self.assertRaisesRegex(ZenithError, "混ざって"):
            fold(self.work)

    def test_accept_updates_everything(self):
        self.card(length=[10, 60], threads=[{"id": "watch", "act": "plant"}], reveal=[{"fact": "killer", "to": ["a", "reader"], "beat": "b1"}],
                  changes=[{"set": "a.place", "to": "倉庫", "was": "港"}])
        put(self.work, "s", "朝倉は鍵を渡した。")
        put(self.work, "s", "朝倉は鍵を渡した。時計は止まっていた。犯人は番場だった。")
        result = accept(self.work, "s")
        self.assertTrue(result["accepted"], result)
        s = fold(self.work)
        self.assertEqual((s.stock["key"], s.of("a")["place"], s.threads["watch"]["planted"]), (2, "倉庫", (3, 1)))
        self.assertIn("killer", s.reader)
        self.assertEqual(tampered(self.work), [])
        (self.root / "accepted/s.txt").write_text("書き換え", encoding="utf-8")
        self.assertEqual(tampered(Work(self.root)), ["s"])
        revoke(self.work, "s", "やり直す")
        self.assertEqual(fold(self.work).stock["key"], 3)

    def test_adopt_checks_before_it_moves(self):
        prop = self.root / "plan/proposals/new.json"
        save(prop, {"facts": [{"id": "wind", "text": "北風が強い。"}]})
        adopt(self.work, prop)
        work = Work(self.root)
        self.assertIn("wind", work.facts)
        self.assertFalse(prop.exists())
        self.assertFalse(drifted(work))
        before = {p: p.read_text(encoding="utf-8") for p in work.files()}
        save(prop, {"threads": [{"id": "t", "kind": "clue", "text": "x", "fact": "none"}]})
        with self.assertRaisesRegex(ZenithError, "元へ戻した"):
            adopt(work, prop)
        self.assertEqual(before, {p: p.read_text(encoding="utf-8") for p in Work(self.root).files()})
        save(prop, {"facts": [{"id": "wind", "text": "南風。"}]})
        with self.assertRaisesRegex(ZenithError, "--replace"):
            adopt(work, prop)
        adopt(work, prop, replace=True)
        self.assertEqual(Work(self.root).facts["wind"]["text"], "南風。")
        doc = load(self.root / "canon/facts.json")
        doc["facts"][0]["text"] = "黙って書き換えた"
        save(self.root / "canon/facts.json", doc)
        self.assertTrue(drifted(Work(self.root)))

    def test_threads(self):
        self.event("e1", [1, 1], [{"thread": "watch", "act": "plant"}, {"thread": "vow", "act": "plant"}])
        self.event("e9", [9, 1], [{"thread": "watch", "act": "pay"}])
        found = {(f["thread"], f["rule"]) for f in audit(self.work)["findings"]}
        self.assertEqual(found, {("watch", "thin_clue"), ("vow", "overdue"), ("vow", "forgotten")})
        self.assertIn(("vow", "unpaid"), {(f["thread"], f["rule"]) for f in audit(self.work, complete=True)["findings"]})


class Seeing(Base):
    def test_secret_modes(self):
        card = self.card()
        self.assertEqual(View(self.work, card).secrets, {"killer": "hidden", "letter": "hidden"})
        card = self.card(pov="c", cast=["c", "b"], beats=[{"id": "b1", "who": "c", "do": "待つ"}])
        self.assertEqual(View(self.work, card).secrets["letter"], "held")
        self.event("e1", [2, 1], [{"know": "letter", "who": ["reader"]}])
        self.assertEqual(View(self.work, card).secrets["letter"], "open")
        self.assertEqual(View(self.work, self.card()).secrets["letter"], "reader_only")
        card = self.card(reveal=[{"fact": "killer", "to": ["reader", "a"], "beat": "b1"}])
        self.assertEqual(View(self.work, card).secrets["killer"], "revealed")

    def test_card_problems(self):
        card = self.card(beats=[{"id": "b1", "who": "a", "do": "名指しする", "needs": ["killer"], "spend": {"key": 4}}])
        self.assertEqual({p["rule"] for p in View(self.work, card).problems}, {"actor_unaware", "stock_over"})
        card = self.card(beats=[{"id": "b1", "who": "b", "do": "打ち明ける", "needs": ["killer"]}, {"id": "b2", "who": "a", "do": "名指しする", "needs": ["killer"]}],
                         reveal=[{"fact": "killer", "to": ["a", "reader"], "beat": "b1"}])
        self.assertEqual(View(self.work, card).problems, [])


class Commands(Base):
    def test_status_and_errors(self):
        code, out, _ = cli("--work", str(self.root), "status")
        self.assertEqual(code, 0)
        self.assertIn("試し", out)
        code, _, err = cli("status", "--work", str(self.root / "canon"))
        self.assertEqual(code, 0, err)
        code, _, err = cli("--work", self._dir.name, "status")
        self.assertEqual(code, 2)
        self.assertIn("zenith new", err)
        code, out, _ = cli("state", "--who", "a", "--json", "--work", str(self.root))
        self.assertEqual(json.loads(out)["朝倉"]["状態"], {"place": "港"})

    def test_migrate_old_samples(self):
        out = Path(self._dir.name) / "m"
        code, text, err = cli("migrate", str(ROOT / "tests/data/v1-scene.json"), "--out", str(out), "--json")
        self.assertEqual(code, 0, err)
        work = Work(out)
        view = View(work, work.card(json.loads(text)["scene"]))
        self.assertEqual(view.problems, [])
        self.assertTrue(view.secrets)


if __name__ == "__main__":
    unittest.main()
