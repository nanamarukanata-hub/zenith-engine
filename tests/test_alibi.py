"""時間割・証言・思い込み。わざと壊した作品は止め、正しい作品は通す。"""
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
from zenith_engine import cli  # noqa: E402
from zenith_engine.base import ZenithError  # noqa: E402
from zenith_engine.check import claims, inspect  # noqa: E402
from zenith_engine.direct import flow, tickets  # noqa: E402
from zenith_engine.store import fold  # noqa: E402
from zenith_engine.store.hours import Hours  # noqa: E402

# ほかの evals にも run.py があるので、名前を分けて読む。
SPEC = importlib.util.spec_from_file_location("alibi_bench", ROOT / "evals/alibi/run.py")
bench = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bench)
DOC = json.loads((ROOT / "evals/alibi/cases.json").read_text(encoding="utf-8"))
# 問題のほうがどちらとも取れる物。直さず、見逃しのまま数えている。
OPEN = {"a-t12", "a-t16"}


class Base(unittest.TestCase):
    def work(self, *edits, world="a"):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        return bench.build(bench.edited(DOC["worlds"][world], edits), Path(box.name), False)

    def zenith(self, work, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = cli.main(["--work", str(work.root), *args])
        return code, out.getvalue()


class Cases(Base):
    def test_every_case_in_both_forms(self):
        for case in DOC["cases"]:
            for game in (False, True) if "lines" in case else (False,):
                if case["id"] in OPEN:
                    continue
                with self.subTest(case["id"], game=game):
                    rules = bench.run(case, DOC["worlds"], game, False)
                    self.assertIn(case["want"], rules) if case["want"] else self.assertEqual(rules, [])


class Roads(Base):
    def test_distances(self):
        h = Hours(self.work())
        self.assertEqual([h.far("study", "hall"), h.far("study", "inn"), h.far("study", "light"), h.far("boat", "station")], [1, 0, 20, 33])
        self.assertEqual([h.far("inn", "station", "車"), h.far("inn", "station", "?"), h.far("inn", "station", "舟")], [8, 8, None])
        self.assertEqual([h.find("大広間"), h.find("潮見荘の書斎"), h.find("大広間と書斎"), h.find("裏山"), h.find(None)], ["hall", None, None, None, None])

    def test_one_way_and_unknown_roads(self):
        clock = "canon/clock.json"
        h = Hours(self.work([clock, "roads/0/oneway", True]))
        self.assertEqual([h.far("inn", "boat"), h.far("boat", "inn")], [8, None])

    def test_spelling_mistakes_stop_the_load(self):
        clock = "canon/clock.json"
        for path, value, word in (("events/0/until", "D1 17:00", "until"), ("events/0/place", "attic", "places"), ("says/0/kind", "joke", "kind"), ("says/2/why", None, "why"),
                                  ("says/2/broken", ["nothing"], "facts"), ("says/0/edge", "start", "edge"), ("places/hall/in", "hall", "循環"), ("roads/0/to", "moon", "places"), ("events/0/when", 1, "when")):
            with self.subTest(path), self.assertRaisesRegex(ZenithError, word):
                self.work([clock, path, value]).cards  # noqa: B018
        for path, value, word in (("mislead/0/by", None, "by"), ("mislead/0/kind", "trick", "by"), ("mislead/0/fact", "x", "facts"), ("mislead/0/to", ["ghost"], "ghost|知らない")):
            with self.subTest(path), self.assertRaisesRegex(ZenithError, word):
                self.work(["plan/c02s1.json", path, value]).cards  # noqa: B018


class Beliefs(Base):
    def test_a_belief_lasts_until_the_truth_is_known(self):
        work = self.work()
        for card in work.cards.values():
            work.journal.add("import", card["id"], at=card["at"], time=card.get("time"), branch="main", changes=bench_changes(card))
        during, after = fold(work, "2.2"), fold(work)
        self.assertEqual(during.beliefs["satomi"]["keys"]["as"], "書斎の鍵は一本しかない")
        self.assertEqual(during.beliefs["reader"]["keys"]["from"], "kuga")
        self.assertEqual((after.beliefs["satomi"], after.beliefs["reader"]), ({}, {}))
        self.assertIn("思い込み", self.zenith(work, "state", "--at", "2.2")[1])

    def test_a_belief_held_from_the_start(self):
        wrong = [dict(who=["satomi"], **{"as": "書斎の鍵は一本"}, kind="mistake", why="古い見取り図を見た")]
        work = self.work(["canon/facts.json", "facts/0/wrong", wrong])
        self.assertIn("satomi", fold(work, "1.1").beliefs)
        with self.assertRaisesRegex(ZenithError, "思い込めない"):
            self.work(["canon/facts.json", "facts/0/wrong", [dict(wrong[0], who=["kuga"])]])

    def test_the_writer_is_not_told_that_it_is_a_lie(self):
        work = self.work()
        card = work.card("c02s1")
        said = tickets.writer(work, card)
        self.assertIn("久我は「書斎の鍵は一本しかない」と言う", said)
        self.assertNotRegex(said, "嘘。|二本|合鍵|刺したこと")
        self.assertIn("（嘘。合鍵で入れたことを隠す）", tickets.talker(work, card))
        mine = self.work(["plan/c02s1.json", "pov", "kuga"])
        self.assertIn("（嘘。合鍵で入れたことを隠す）", tickets.writer(mine, mine.card("c02s1")))

    def test_the_claim_sheet_asks_about_the_lie(self):
        work = self.work(["plan/c02s1.json", "pov", "kuga"])
        card, body = work.card("c02s1"), "　久我は鍵を置いた。書斎の鍵は一本しかない。\n「誰の鍵ですか」\n　部屋を出た。\n"
        items = {i["id"]: i for i in claims.sheet(work, card, body)["items"]}
        self.assertIn("数えない", items["fact:keys"]["ask"])
        got = claims.judge(work, card, body, dict(answers=[dict(id="lie:keys", answer="absent"), dict(id="fair:keys", answer="yes", quote="書斎の鍵は一本しかない")]))
        self.assertLessEqual({"lie_missing", "narrator_lies"}, {f["rule"] for f in got["findings"]})


class Flow(Base):
    def test_an_impossible_card_is_sent_back_before_writing(self):
        work = self.work(["plan/c01s2.json", "time", "D1 21:25"])
        step = flow.scene_step(work, work.card("c01s2"))
        self.assertEqual(step["role"], "architect")
        self.assertIn("8分の道に、5分しか無い", step["why"])
        self.assertEqual(flow.scene_step(self.work(), self.work().card("c01s2"))["role"], "writer")

    def test_the_command_prints_the_table(self):
        code, text = self.zenith(self.work(["canon/clock.json", "roads/1", None], ["canon/clock.json", "events/-", dict(id="x", time="D1", who=["kuga"], do="いる")]), "alibi")
        self.assertEqual(code, 0, text)
        for word in ("1日目", "20:00〜20:05 書斎　久我・三好", "食い違いは無い", "道のりが書かれていない", "時刻が無い"):
            self.assertIn(word, text)
        self.assertIn("■ 1931-05-02", self.zenith(self.work(world="b"), "alibi")[1])
        self.assertIn("△", self.zenith(self.work(), "gap")[1])

    def test_a_work_without_a_timetable_is_untouched(self):
        for kind in ("places", "roads", "events", "says"):
            self.assertNotIn(kind, json.dumps(json.loads((ROOT / "examples/lost-property/canon/facts.json").read_text(encoding="utf-8"))))
        from zenith_engine.store import Work
        work = Work(ROOT / "examples/lost-property")
        body = (ROOT / "examples/lost-property/accepted/c01s1.txt").read_text(encoding="utf-8")
        self.assertFalse({"testimony_off", "travel_short", "road_mismatch"} & {f["rule"] for f in inspect(work, work.card("c01s1"), body)["findings"]})
        self.assertNotIn("人物の言い分", tickets.writer(work, work.card("c01s1")))


def bench_changes(card):
    from zenith_engine.store.card import changes
    return changes(card)


if __name__ == "__main__":
    unittest.main()
