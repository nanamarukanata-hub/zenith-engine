"""話をまたいで読む人のための検査：癖の台帳、忘れていく読者、情報の配分、会話の設計。"""
import json
from pathlib import Path
import sys

from tests.test_store import Base, cli
from zenith_engine.base import ZenithError, load, save
from zenith_engine.check import habit, inspect
from zenith_engine.check.gap import chart
from zenith_engine.direct import tickets
from zenith_engine.lang.text import Page
from zenith_engine.store import Work
from zenith_engine.store.commit import put
from zenith_engine.store.memory import Reader, fresh
from zenith_engine.store.threads import audit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evals/craft"))


class Habits(Base):
    def three(self, *bodies, **kw):
        for n, body in enumerate(bodies, 1):
            self.card(f"s{n}", at=[n, 1], length=[1, 900], **kw)
            if n < len(bodies):
                put(self.work, f"s{n}", body)
        return [f for f in inspect(self.work, self.work.card(f"s{len(bodies)}"), bodies[-1])["findings"] if f["rule"].startswith("habit_")]

    def test_planted_habits_are_found_and_a_clean_series_is_quiet(self):
        import run
        clean, out = run.planted()
        self.assertEqual({k: v for k, v in clean.items() if v}, {})
        self.assertGreaterEqual(sum(r["hit"] for r in out), 29, [r["id"] for r in out if not r["hit"]])

    def test_kinds_of_ending(self):
        for text, kind in (("　朝倉は帳面を閉じ、紐をかけた。", "しぐさ"), ("　窓の外で、雨がまた強くなった。", "景色や音"), ("「もう遅い」\n　と番場は言った。", "台詞"),
                           ("　扉には錠が下りていた。", "説明"), ("　朝倉は坂を下りて行った。", "立ち去る"), ("　それが、始まりだったのかもしれない。", "総括"), ("　誰が鍵を替えたのか。", "問い")):
            self.assertEqual(habit.closing(Page(text))[0], kind, text)

    def test_only_a_run_is_reported(self):
        a, b, c = "　鍵を渡した。朝倉は帳面を閉じた。", "　番場が来た。朝倉は札を裏へ返した。", "　扉が閉まる。朝倉は紐を強く引いた。"
        self.assertEqual([f["rule"] for f in self.three(a, b, c)], ["habit_closing"])
        self.assertEqual(self.three(a, "　番場が来た。「もう遅い」", c), [])

    def test_settled_gestures_and_names_may_repeat(self):
        said = ["　番場は首の後ろを掻いた。鍵の話だ。", "　首の後ろを掻いて、番場が笑う。扉があった。", "　番場は首の後ろを掻く。「帰れ」"]
        self.assertIn("habit_gesture", {f["rule"] for f in self.three(*said)})
        save(self.root / "canon/c.json", {"facts": [{"id": "neck", "text": "番場は、嘘をつく時に首の後ろを掻く。"}]})
        self.assertNotIn("habit_gesture", {f["rule"] for f in inspect(Work(self.root), Work(self.root).card("s3"), said[-1])["findings"]})

    def test_the_last_work_counts_too(self):
        old = self.root.parent / "前作"
        old.mkdir()
        (old / "1.txt").write_text("　雨だった。まるで濡れた封筒のような顔で、母が立っていた。\n", encoding="utf-8")
        doc = load(self.root / "zenith.json")
        save(self.root / "zenith.json", {**doc, "habits": ["../前作"]})
        found = self.three("　番場は濡れた封筒みたいな顔をした。鍵を渡した。")
        self.assertEqual([f["rule"] for f in found], ["habit_simile"])
        self.assertIn("封筒", tickets.writer(self.work, self.work.card("s1")))
        save(self.root / "zenith.json", {**doc, "habits": ["../無い"]})
        with self.assertRaisesRegex(ZenithError, "本文"):
            self.three("　番場は待った。")

    def test_tickets_say_what_to_change(self):
        self.three("　鍵を渡した。朝倉は帳面を閉じた。", "　番場が来た。朝倉は札を裏へ返した。", "　扉が閉まる。")
        said = tickets.writer(self.work, self.work.card("s3"))
        self.assertIn("直前の2場面は、どれも「しぐさ」", said)
        self.assertIn("直前の2場面は、どれも「しぐさ」", tickets.architect(self.work, "card"))
        self.assertNotIn("続けて読む人", tickets.writer(self.work, self.work.card("s1")))

    def test_the_command_reads_plain_files(self):
        paths = []
        for n in range(3):
            paths.append(self.root.parent / f"{n}.txt")
            paths[-1].write_text(f"　{n}番の扉の前で、言いかけた言葉を飲み込んだ。\n　紐を結び直した。\n", encoding="utf-8")
        code, out, _ = cli("habit", *map(str, paths), "--json")
        doc = json.loads(out)
        self.assertEqual((code, doc["場面"]), (0, 3))
        self.assertIn("言いかけた言葉を飲み込んだ", doc["同じ言い回し"][0])
        self.assertTrue(any("同じ終わり方" in x for x in doc["続けて読むと気になる所"]))


class Memory(Base):
    def long(self, n, size=20000, **kw):
        self.card(f"s{n}", at=[n, 1], length=[1, 90000], **kw)
        put(self.work, f"s{n}", "　" + "あ" * size)

    def test_memory_fades_and_lasts_longer_when_repeated(self):
        self.assertEqual([fresh(gone, 1) for gone in (0, 5000, 15000, 30000, 50000)], [5, 4, 3, 2, 1])
        self.assertEqual([fresh(50000, times) for times in (1, 2, 5)], [1, 2, 4])

    def test_a_thread_is_forgotten_by_length_not_only_by_chapters(self):
        self.long(1, threads=[{"id": "watch", "act": "plant"}])
        self.long(2)
        self.assertEqual(audit(self.work)["findings"], [])
        for n in (1, 2):
            self.work.journal.add("accept", f"s{n}", at=[n, 1], changes=[{"thread": "watch", "act": "plant"}] if n == 1 else [], draft=dict(file=f"drafts/s{n}.r1.txt", chars=20001, sha256=""))
        self.long(3)
        work = Work(self.root)
        self.assertEqual([(f["thread"], f["rule"]) for f in audit(work)["findings"]], [("watch", "forgotten")])
        self.long(4, threads=[{"id": "watch", "act": "pay"}])
        self.assertIn("faded_pay", {f["rule"] for f in chart(Work(self.root))["findings"]})
        self.assertIn("忘れかけていること", tickets.writer(Work(self.root), Work(self.root).card("s4")))
        save(self.root / "zenith.json", {**load(self.root / "zenith.json"), "memory": 400000})
        self.assertNotIn("faded_pay", {f["rule"] for f in chart(Work(self.root))["findings"]})

    def test_the_writer_knows_who_is_new_and_who_faded(self):
        self.long(1, cast=["a", "b"])
        for n in (2, 3):
            self.long(n, cast=["a"], beats=[{"id": "x", "who": "a", "do": "待つ"}])
        self.long(4, cast=["a", "b", "c"])
        said = tickets.writer(self.work, self.work.card("s4"))
        self.assertIn("初めて会う人物：千秋", said)
        self.assertIn("忘れかけている人物：番場（第1章 場面1から出ていない", said)
        self.assertNotIn("この場面に来た読者", tickets.writer(self.work, self.work.card("s1")))
        put(self.work, "s3", "　番場の名を、朝倉は一度だけ口にした。")
        self.assertEqual(Reader(self.work, self.work.card("s4")).recall(Reader(self.work, self.work.card("s4")).met("b"))[0], 5)


class Channels(Base):
    def test_what_only_the_side_story_tells(self):
        self.card("s1", at=[1, 1])
        self.card("s2", at=[2, 1], channel="side", pov="b", cast=["b", "c"], beats=[{"id": "x", "who": "b", "do": "打ち明ける"}],
                  reveal=[{"fact": "killer", "to": ["reader", "a"], "beat": "x"}], threads=[{"id": "watch", "act": "plant"}])
        self.card("s3", at=[3, 1], pov="a", cast=["a", "c"], use=["killer"], threads=[{"id": "watch", "act": "pay"}])
        found = {(f["scene"], f["rule"]) for f in chart(self.work)["findings"]}
        self.assertLessEqual({("s3", "side_only")}, found)
        self.assertEqual(sum(f["rule"] == "side_only" for f in chart(self.work)["findings"]), 2)
        said = tickets.writer(self.work, self.work.card("s3"))
        self.assertIn("本編だけを読む人が知らないこと：犯人は番場だ。", said)
        self.assertIn("初めて会う人物：千秋", said)
        self.assertIn("出す所：サイド", tickets.writer(self.work, self.work.card("s2")))
        # 本編でも言っておけば、鳴らない。
        self.card("s2b", at=[2, 2], reveal=[{"fact": "killer", "to": ["reader", "a"], "beat": "b1"}], threads=[{"id": "watch", "act": "touch"}])
        found = {(f["scene"], f["rule"]) for f in chart(self.work)["findings"]}
        self.assertNotIn(("s3", "side_only"), found)
        self.assertIn(("s2b", "split_reveal"), found)

    def test_channel_names_are_checked(self):
        with self.assertRaisesRegex(ZenithError, "channel"):
            self.card("s1", channel="twitter").get("id")
