import json
from pathlib import Path
import tempfile
import unittest

from tests.test_store import ROOT, Base, cli
from zenith_engine.base import ZenithError, save
from zenith_engine.check import claims, gap, inspect, patch, standing, style
from zenith_engine.check.rules import RULES
from zenith_engine.lang import Page
from zenith_engine.store import Work
from zenith_engine.store.commit import put
from zenith_engine.store.migrate import convert
from zenith_engine.recall.index import of_work

BENCH = Path(__file__).resolve().parents[1] / "evals/bench"


class Drafts(unittest.TestCase):
    """比較のために実モデルが書いた稿。人が読んで正しい文を、誤りと言わない。"""

    def test_no_false_errors(self):
        duel = ROOT / "tests/data/drafts"
        for name, scene in (("scriptorium", "c05s1"), ("bridge", "c06s2"), ("theatre", "c01s1")):
            work = Work(duel / "works" / name)
            for arm in ("v1", "v2"):
                report = inspect(work, work.card(scene), (duel / f"{name}.{arm}.txt").read_text(encoding="utf-8"))
                self.assertEqual([f for f in report["findings"] if f["severity"] == "error"], [], f"{name}.{arm}")


class Bench(unittest.TestCase):
    """検定稿の基準。割ったら、規則を直すか、弱めるかを決める。"""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location("bench_run", BENCH / "run.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        cls.result, cls.rows = module.measure()

    def test_machine_floor(self):
        dev, hold = self.result["dev"], self.result["holdout"]
        self.assertGreaterEqual(dev["caught"] / dev["of"], 0.9)
        self.assertGreaterEqual(hold["caught"] / hold["of"], 0.7)
        self.assertEqual((dev["false_errors"], hold["false_errors"]), (0, 0))

    def test_recall_goal(self):
        self.assertGreaterEqual(min(self.result["recall@10"].values()), 17)


class Probes(unittest.TestCase):
    """1.7.0 の弱点を見つけた時と、同じ稿、同じ問い。"""
    pad = "　霧はまだ深く、岸の声は届かない。翠は手のひらで濡れた手すりを拭い、次の音を待っていた。向こう岸の時計台で何かが二度鳴って、誰かが戸を閉めた。"
    fine = "　冬馬は錨を打った。翠は青い灯を点けた。沖から船笛が返った。"

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        root = Path(self._dir.name) / "w"
        convert([str(Path(__file__).parent / "data/v1-scene.json")], root)
        extra = {"far": "岬の灯台守は左足を引きずる。", "fish": "市場の魚は朝だけ安い。", "swim": "翠の弟は泳げない。", "clock": "時計台の鐘は二度鳴る。"}
        save(root / "canon/probe.json", {"facts": [{"id": k, "text": v} for k, v in extra.items()]})
        self.work = Work(root)
        self.card = next(iter(self.work.cards.values()))

    def errors(self, body):
        return [f["rule"] for f in inspect(self.work, self.card, body + self.pad)["findings"] if f["severity"] == "error"]

    def test_leaks(self):
        self.assertEqual(self.errors(self.fine), [])
        caught = [bool([f for f in inspect(self.work, self.card, self.fine + leak + self.pad)["findings"] if f["rule"].startswith("secret_") and f["severity"] != "note"])
                  for leak in ("あれは星読師の艇だ。", "あれは星を読む男の艇だ。", "あれはほしよみしの艇だ。", "積み荷は銀の砂だった。")]
        self.assertEqual(caught, [True, True, False, True])
        # 読みを書けば、かな書きも捕まる。
        self.work.facts["late"]["secret"]["read"] = ["ほしよみし"]
        self.assertIn("secret_reading", self.errors(self.fine + "あれはほしよみしの艇だ。"))

    def test_denials(self):
        got = self.errors("　冬馬は錨を打たなかった。翠は青い灯を点けなかった。船笛は鳴らなかった。")
        self.assertGreaterEqual(len([r for r in got if r.startswith("beat_")]), 3, got)

    def test_recall(self):
        index = of_work(self.work)
        hits = [want in [k for k, _ in index.search(q, 3)] for q, want in (("足の悪い老人", "far"), ("灯台守", "far"), ("弟が海に落ちたら", "swim"), ("カネの音", "clock"))]
        self.assertGreaterEqual(sum(hits), 3, hits)


class Actions(Base):
    def rules(self, body, **card):
        c = self.card(length=[1, 400], **card)
        return {f["rule"] for f in inspect(self.work, c, body, styled=False)["findings"]}

    def test_a_promise_to_stop(self):
        """「倒れるのをやめる」と約束した行動は、やめた本文で済んだことになる。"""
        beats = [{"id": "fall", "who": "a", "do": "倒れる途中で、倒れるのをやめる。", "mark": "途中"}]
        self.assertFalse({"beat_denied", "beat_tried"} & self.rules("その途中で、倒れるのをやめた。", beats=beats))
        beats[0]["do"] = "坂の途中で、荷物を下ろす。"
        self.assertIn("beat_denied", self.rules("その途中で、荷物を下ろさなかった。", beats=beats))

    def test_three_denied_actions(self):
        """1.7.0 が全部見逃した、行動の否定。"""
        beats = [{"id": f"b{i}", "who": "a", "do": d, "mark": m} for i, (d, m) in enumerate((("錨を打つ", "錨"), ("綱を切る", "綱"), ("灯を消す", "灯")))]
        c = self.card(length=[1, 400], beats=beats)
        body = "朝倉は錨を打たなかった。綱を切ることもしなかった。灯を消さずに、船を出した。"
        found = [f for f in inspect(self.work, c, body, styled=False)["findings"] if f["rule"] in ("beat_denied", "beat_missing", "beat_tried")]
        self.assertEqual(len(found), 3, found)
        self.assertEqual(self.rules("朝倉は錨を打った。綱を切った。灯を消した。", beats=beats) & {"beat_denied", "beat_missing", "beat_tried"}, set())

    def test_secret_in_the_wrong_mouth(self):
        body = "「犯人は番場だ」と朝倉が言った。朝倉は鍵を渡した。扉が閉まる。"
        self.assertTrue({"secret_word", "speaker_unaware"} & self.rules(body))
        self.assertFalse({"secret_word", "speaker_unaware"} & self.rules("朝倉は鍵を渡した。扉が閉まる。"))


class Claims(Base):
    body = "朝倉は番場に鍵を渡した。番場は受け取った鍵を見なかった。扉が閉まる。"

    def answers(self, card, **change):
        out = []
        for item in claims.sheet(self.work, card, self.body)["items"]:
            key = item["id"]
            a = {"id": key}
            if key.startswith("beat:"):
                a.update(answer="done", quote="朝倉は番場に鍵を渡した")
            elif key.startswith("stock:"):
                a["value"] = 2
            elif key in ("pov", "new", "typo"):
                a["items"] = []
            else:
                a["answer"] = "no" if key == "after" or key.startswith("aware:") else "absent"
            out.append({**a, **change.get(key, {})})
        return {"answers": out}

    def test_engine_decides_not_the_model(self):
        card = self.card(length=[1, 400])
        judge = lambda **c: claims.judge(self.work, card, self.body, self.answers(card, **c))  # noqa: E731
        self.assertEqual(judge()["status"], "ok")
        self.assertEqual(judge(**{"beat:b1": {"answer": "denied"}})["findings"][0]["rule"], "beat_denied")
        self.assertEqual(judge(**{"stock:key": {"value": 3}})["status"], "failed")
        self.assertEqual(judge(**{"secret:killer": {"answer": "stated", "quote": "鍵を見なかった"}})["status"], "failed")
        self.assertEqual(judge(**{"secret:killer": {"answer": "guessable", "quote": "鍵を見なかった"}})["status"], "ok")
        # 本文に無い引用と、答えの抜けは、合格にしない。
        self.assertEqual(judge(**{"beat:b1": {"quote": "朝倉は扉を蹴った"}})["status"], "incomplete")
        short = self.answers(card)
        short["answers"].pop()
        self.assertEqual(claims.judge(self.work, card, self.body, short)["status"], "incomplete")

    def test_only_the_same_draft_counts(self):
        card = self.card(length=[1, 400])
        claims.file(self.work, card, self.body, self.answers(card))
        self.assertEqual(standing(self.work, card, self.body)["claims"], "ok")
        # 稿を変えたら、同じ答えでも引き直しになる。
        self.assertNotEqual(standing(self.work, card, self.body + "番場は笑った。")["claims"], "ok")

    def test_commercial_works_need_the_sheet(self):
        doc = json.loads((self.root / "zenith.json").read_text(encoding="utf-8"))
        save(self.root / "zenith.json", {**doc, "commercial": True})
        card = self.card(length=[1, 400])
        self.assertTrue(any(f["rule"] == "unanswered" for f in standing(self.work, card, self.body)["errors"]))


class Gap(Base):
    def test_still_scene_and_early_reveal(self):
        self.card("s1", at=[1, 1], beats=[{"id": "b1", "who": "a", "do": "座る"}])
        self.card("s2", at=[2, 1], turn="番場が疑われる。", reveal=[{"fact": "killer", "to": ["reader", "a"]}])
        found = {(f["scene"], f["rule"]) for f in gap.chart(Work(self.root))["findings"]}
        self.assertIn(("s1", "static_scene"), found)
        self.assertIn(("s2", "no_clue"), found)
        self.assertNotIn(("s2", "static_scene"), found)
        row = gap.chart(Work(self.root))["scenes"][1]["know"]["killer"]
        self.assertEqual((row["reader"], row["a"], row["b"]), ((False, True), (False, True), (True, True)))


class Patching(Base):
    def test_worse_patches_are_thrown_away(self):
        card = self.card(length=[1, 400])
        body = "　朝倉は鍵を渡さなかった。\n　扉が閉まる。\n"
        good = patch.replace(self.work, card, body, 1, "　朝倉は鍵を渡した。")
        self.assertTrue(good["patched"])
        self.assertIn("鍵を渡した。\n　扉が", good["body"])
        for bad, why in (("　朝倉は鍵を渡した。犯人は番場だった。", "worse"), ("　朝倉はクロフォードに鍵を渡した。", "unknown")):
            result = patch.replace(self.work, card, body, 1, bad)
            self.assertFalse(result["patched"])
            self.assertTrue(result[why])
            self.assertEqual(result["body"], body)
        with self.assertRaises(ZenithError):
            patch.replace(self.work, card, body, 9, "x")


class Prose(unittest.TestCase):
    def rules(self, text):
        return {f["rule"] for f in style.check(Page(text))}

    def test_notation_is_fixed_not_only_reported(self):
        raw = "　「待て。」と言った。\n　本当か！行くぞ…。\n　ﾃﾞｰﾀを見た。。"
        self.assertLessEqual({"period_in_quote", "space_after_mark", "single_mark", "half_width", "doubled_mark"}, self.rules(raw))
        clean = style.tidy(raw)
        self.assertEqual(clean, "　「待て」と言った。\n　本当か！　行くぞ……。\n　データを見た。")
        self.assertLessEqual(self.rules(clean), {"short_run"})      # 表記の指摘は残らない
        self.assertEqual(style.tidy(clean), clean)

    def test_habits(self):
        self.assertIn("told_feeling", self.rules("「帰れ」\n　その声には、怒りが滲んでいた。"))
        self.assertIn("moral_close", self.rules("　彼は箱を閉じた。\n　それだけで、今夜は十分だった。"))
        self.assertIn("one_line_paragraphs", self.rules("\n".join("　" + x for x in ("朝だ。", "寒い。", "鐘が鳴る。", "誰もいない。", "扉が開く。"))))
        self.assertEqual(self.rules((BENCH / "drafts/c03s1.txt").read_text(encoding="utf-8")), set())

    def test_check_works_without_a_work(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.txt"
            path.write_text("「待て。」", encoding="utf-8")
            code, out, _ = cli("check", "--file", str(path))
            self.assertEqual(code, 0)
            self.assertIn("句点", out)
            self.assertIn("作品の外なので", out)
            self.assertEqual(cli("tidy", str(path), "--write")[0], 0)
            self.assertEqual(path.read_text(encoding="utf-8"), "「待て」")


class Proof(unittest.TestCase):
    # 物差しの中では、別の名前で数えている規則
    ELSEWHERE = {"voice_other": "evals/voice/run.py（別人の10行）", "lore_locked": "evals/lore/run.py の locked", "habit_opening": "evals/craft/run.py の opening", "habit_phrase": "evals/craft/run.py の phrase"}

    def test_every_rule_is_used_and_has_a_measure(self):
        """どこからも呼ばれない規則と、テストにも物差しにも出てこない規則を残さない。"""
        root = Path(__file__).resolve().parents[1]
        code = "".join(p.read_text(encoding="utf-8") for p in (root / "skills/zenith-engine/scripts/zenith_engine").rglob("*.py") if p.name != "rules.py")
        proof = "".join(p.read_text(encoding="utf-8") for d in ("tests", "evals") for p in (root / d).rglob("*.py"))
        self.assertEqual([r for r in RULES if f'"{r}"' not in code], [])
        self.assertEqual([r for r in RULES if r not in proof and r not in self.ELSEWHERE], [])


class Flow(Base):
    def test_words_kept_out_and_the_end_mark(self):
        self.work.people["a"]["avoid"] = ["やばい"]
        body = "朝倉は番場に鍵を渡した。\n朝倉「やばいな」\n扉が閉まる。\n"
        found = lambda text, **card: {f["rule"] for f in inspect(self.work, self.card(length=[1, 400], **card), text, styled=False)["findings"]} & {"avoid", "stop_missing"}  # noqa: E731
        self.assertEqual(found(body.replace("朝倉「やばいな」", "朝倉は「やばいな」と言った。")), {"avoid"})
        self.assertEqual(found(body.replace("やばいな", "まずいな"), stop_mark="扉が閉まる"), set())
        self.assertEqual(found(body.replace("やばいな", "まずいな"), stop_mark="灯が消える"), {"stop_missing"})
        self.assertEqual(found(body.replace("やばいな", "まずいな"), avoid=["まずい"]), {"avoid"})

    def test_what_was_not_looked_at_is_said(self):
        """指摘が0件でも、見ていないことは結果に出る。直した稿では、前の稿との件数の差も出る。"""
        self.card(length=[1, 400])
        put(self.work, "s", "朝倉は鍵を渡さなかった。扉が閉まる。\n")
        put(self.work, "s", "朝倉は番場に鍵を渡した。扉が閉まる。\n")
        out = json.loads(cli("--work", str(self.root), "check", "s", "--json")[1])
        self.assertEqual(out["errors"], [])
        self.assertTrue(any("台詞集が無い：朝倉・番場" in x for x in out["unseen"]), out["unseen"])
        self.assertTrue(any("確認票" in x for x in out["unseen"]))
        self.assertEqual((out["change"]["誤り"][0] > 0, out["change"]["誤り"][1]), (True, 0))

    def test_step_follows_the_files(self):
        from zenith_engine.direct import flow
        self.card(length=[1, 400])
        step = lambda: flow.step(Work(self.root))["role"]  # noqa: E731
        self.assertEqual(step(), "writer")
        put(self.work, "s", "朝倉は鍵を渡さなかった。扉が閉まる。")
        self.assertEqual(step(), "reviser")
        self.assertIn("行目", flow.ticket(self.work, flow.step(self.work)))
        result = flow.patch(self.work, "s", {"patches": [{"line": 1, "text": "朝倉は番場に鍵を渡した。扉が閉まる。"}]})
        self.assertEqual(len(result["patched"]), 1, result)
        self.assertEqual(step(), "verifier")
        card = self.work.card("s")
        body = "朝倉は番場に鍵を渡した。扉が閉まる。\n"
        rows = []
        for item in claims.sheet(self.work, card, body)["items"]:
            key = item["id"]
            rows.append({"id": key, **({"answer": "done", "quote": "鍵を渡した"} if key.startswith("beat") else {"value": 2} if key.startswith("stock")
                                       else {"items": []} if "items" in item else {"answer": "no" if "no" in item["answer"].split(" / ") else "absent"})})
        self.assertEqual(claims.file(self.work, card, body, {"answers": rows})["status"], "ok")
        self.assertEqual(step(), "author")
        code, out, _ = cli("--work", str(self.root), "accept", "s", "--json")
        self.assertEqual(code, 0, out)
        self.assertEqual(flow.step(Work(self.root))["task"], "card")

    def test_writer_never_sees_what_the_viewpoint_does_not_know(self):
        from zenith_engine.direct import tickets
        facts = json.loads((self.root / "canon/b.json").read_text(encoding="utf-8"))
        facts["facts"][1]["secret"]["cover"] = "番場は、鍵の話になると手を後ろへ回す。"
        save(self.root / "canon/b.json", facts)
        card = self.card()
        text = tickets.writer(self.work, card)
        self.assertNotIn("犯人", text)
        self.assertNotIn("偽物", text)
        self.assertIn("手を後ろへ回す", text)
        self.assertNotIn("番場は、鍵の話", tickets.writer(self.work, self.card(cast=["a", "c"])))

    def test_auto_run_stops_for_the_author(self):
        from zenith_engine.connect import run as auto
        self.card(length=[1, 400])
        calls = []

        def fake(prompt, **_):
            calls.append(prompt)
            if "# 執筆" in prompt:
                return dict(text="承知しました。以下が本文です。\n\n朝倉は番場に鍵を渡した。扉が閉まる。", cost=0, out=1)
            ids = [line[2:].split("　")[0] for line in prompt.split("## 質問")[1].split("## 本文")[0].splitlines() if line.startswith("- ")]
            rows = [{"id": k, **({"answer": "done", "quote": "鍵を渡した"} if k.startswith("beat") else {"value": 2} if k.startswith("stock") else {"items": []} if k in ("pov", "new", "typo")
                                 else {"answer": "no" if k == "after" or k.startswith("aware") else "absent"})} for k in ids]
            return dict(text="```json\n" + json.dumps({"answers": rows}, ensure_ascii=False) + "\n```", cost=0, out=1)

        auto.VIA["fake"] = fake
        self.addCleanup(auto.VIA.pop, "fake")
        result = auto.run(self.root, 5, "fake", log=lambda *_: None)
        self.assertEqual((len(calls), result["next"]["role"]), (2, "author"), result)
        self.assertFalse((self.root / "accepted/s.txt").exists())
        self.assertNotIn("承知", (self.root / "drafts/s.r1.txt").read_text(encoding="utf-8"))
        with self.assertRaises(ZenithError):
            auto.run(self.root, 0, "fake")


class Local(unittest.TestCase):
    def test_only_this_machine(self):
        from zenith_engine.connect.models import local
        for url in ("http://example.com/v1", "https://127.0.0.1/v1", "file:///etc/passwd"):
            with self.assertRaises(ZenithError):
                local("x", url=url)


if __name__ == "__main__":
    unittest.main()
