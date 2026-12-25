import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from tests.test_store import Base, cli
from zenith_engine.base import ZenithError
from zenith_engine.connect import mcp
from zenith_engine.direct import desk, flow, learn
from zenith_engine.direct.extract import document, prose
from zenith_engine.cli import main as run
from zenith_engine.judge import ballot, duel
from zenith_engine.store import Work
from zenith_engine.store.commit import accept, adopt, put

ROOT = Path(__file__).resolve().parents[1]


class Desk(Base):
    def setUp(self):
        super().setUp()
        self.card(length=[1, 400])

    def test_ticket_and_answer(self):
        laid = desk.lay(self.work, flow.step(self.work))
        self.assertTrue(Path(laid["ticket"]).is_file())
        self.assertEqual(desk.take(self.root), [])
        Path(laid["answer"]).write_text("朝倉は番場に鍵を渡した。扉が閉まる。", encoding="utf-8")
        self.assertEqual(desk.take(self.root)[0]["draft"], "s.r1.txt")
        self.assertEqual(flow.step(Work(self.root))["role"], "verifier")
        self.assertTrue((self.root / "desk/done/s.r0.writer.md").is_file())

    def test_answers_to_old_drafts_are_refused(self):
        put(self.work, "s", "朝倉は鍵を渡さなかった。扉が閉まる。")
        laid = desk.lay(self.work, flow.step(self.work))
        self.assertEqual(laid["role"], "reviser")
        put(self.work, "s", "朝倉は別の稿を書いた。扉が閉まる。")
        Path(laid["answer"]).write_text('{"patches": [{"line": 1, "text": "朝倉は鍵を渡した。"}]}', encoding="utf-8")
        self.assertIn("変わった", desk.take(self.root)[0]["error"])

    def test_design_waits_for_the_author(self):
        doc = {"card": {"id": "t", "at": [4, 1], "pov": "a", "cast": ["a", "z"], "goal": "会う", "stop": "別れる", "beats": [{"id": "x", "who": "z", "do": "名乗る"}]},
               "proposal": {"people": {"z": {"name": "座間"}}}}
        result = desk.design(self.work, json.loads(json.dumps(doc)))
        self.assertEqual(flow.step(Work(self.root))["role"], "author")
        self.assertNotIn("t", Work(self.root).cards)
        adopt(Work(self.root), self.root / "plan/proposals" / result["proposal"])
        self.assertIn("t", Work(self.root).cards)
        # 正本に無い人物を使うカードは、提案なしでは入らない。
        doc["card"].update(id="u", at=[5, 1], cast=["a", "q"], beats=[{"id": "x", "who": "q", "do": "名乗る"}])
        with self.assertRaises(ZenithError):
            desk.design(Work(self.root), {"card": doc["card"]})
        self.assertFalse((self.root / "plan/u.json").exists())

    def test_new_facts_become_a_proposal(self):
        put(self.work, "s", "朝倉は番場に鍵を渡した。塔の番人は、毎朝六時に鐘を鳴らす。扉が閉まる。")
        laid = desk.lay(self.work, flow.step(self.work))
        self.assertEqual(laid["role"], "verifier")
        from zenith_engine.check import claims
        from zenith_engine.base import read_text
        body = read_text(self.root / "drafts/s.r1.txt")
        answers = []
        for item in claims.sheet(self.work, self.work.card("s"), body)["items"]:
            choices = item.get("answer", "").split(" / ")
            row = {"id": item["id"], **({"answer": "done", "quote": "鍵を渡した"} if "done" in choices else {"answer": "no"} if "no" in choices else {"answer": "absent"} if "absent" in choices else {})}
            if item["id"] == "new":
                row["items"] = [{"text": "塔の番人は、毎朝六時に鐘を鳴らす。", "quote": "毎朝六時に鐘を鳴らす"}, {"text": "本文に無い話。", "quote": "ここには無い"}]
            answers.append(row)
        Path(laid["answer"]).write_text(json.dumps({"answers": answers}, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(desk.take(self.root)[0]["正本に加える候補"], ["塔の番人は、毎朝六時に鐘を鳴らす。"])
        work = Work(self.root)
        with self.assertRaises(ZenithError):
            flow.keep(work, "s", [2])
        made = flow.keep(work, "s", [1])
        adopt(work, Path(made["proposal"]))
        work = Work(self.root)
        self.assertEqual(work.facts["s-1"]["known"], work.card("s")["cast"])
        self.assertEqual(flow.grown(work, "s"), [])

    def test_ahead_lays_several(self):
        self.card("t", at=[4, 1], length=[1, 400])
        code, out, _ = cli("--work", str(self.root), "next", "--ahead", "1", "--json")
        self.assertEqual((code, [m["scene"] for m in json.loads(out)]), (0, ["s", "t"]))


class Learning(Base):
    def test_repeated_cuts_become_candidates(self):
        for n in range(1, 4):
            self.card(f"s{n}", at=[n, 1], length=[1, 900], beats=[{"id": "b1", "who": "a", "do": "鍵を渡す", "mark": "鍵を渡した"}])
            draft = f"　朝倉は鍵を渡した。番場は小さく息を呑んだ。\n　{n}つ目の扉が閉まる。\n　それが、始まりだったのかもしれない。"
            put(self.work, f"s{n}", draft)
            final = self.root / "final.txt"
            final.write_text(draft.replace("番場は小さく息を呑んだ。", "番場は鍵を袖で拭いた。").replace("\n　それが、始まりだったのかもしれない。", ""), encoding="utf-8")
            self.assertTrue(accept(self.work, f"s{n}", final)["accepted"])
        result = learn.study(Work(self.root))
        self.assertEqual(result["scenes"], 3)
        said = "".join(result["rules"])
        self.assertIn("息を呑", said)
        self.assertIn("終わりを", said)
        self.assertNotIn("鍵を渡", said)
        adopt(Work(self.root), self.root / "plan/proposals/learn.json")
        work = Work(self.root)
        card = self.card("s4", at=[4, 1], length=[1, 900])
        from zenith_engine.check import inspect
        from zenith_engine.direct.tickets import writer
        self.assertIn("house_rule", {f["rule"] for f in inspect(work, card, "　朝倉は鍵を渡した。番場は小さく息を呑んだ。扉が閉まる。")["findings"]})
        self.assertIn("終わりを", writer(Work(self.root), card))
        self.assertEqual(learn.study(work)["rules"], [])


class Answers(unittest.TestCase):
    def test_wrapping_is_removed_and_text_is_kept(self):
        body = "　朝だ。\n「おはよう」\n　扉が閉まる。\n"
        for raw in (body, f"```\n{body}```", f"承知しました。本文です。\n\n---\n{body}", f"# 第一章\n\n{body}", f"{body}\n---\n"):
            self.assertEqual(prose(raw), body, raw)
        # 「以下」で始まる本文の行や、途中の区切りは、消さない。
        self.assertEqual(prose("　以下の者は、残れ。\n　掲示は一枚だった。"), "　以下の者は、残れ。\n　掲示は一枚だった。\n")
        self.assertEqual(document('はい。\n```json\n{"a": [1]}\n```\n以上です。'), {"a": [1]})
        self.assertEqual(document('{"a": "}"} 補足'), {"a": "}"})
        with self.assertRaises(ZenithError):
            document("ありません")


class Mcp(Base):
    def talk(self, *messages):
        out = io.StringIO()
        mcp.serve(self.root, io.StringIO("\n".join(m if isinstance(m, str) else json.dumps(m) for m in messages) + "\n"), out)
        return [json.loads(line) for line in out.getvalue().splitlines()]

    def test_both_generations(self):
        meta = {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}}
        ask = lambda n, method, **p: {"jsonrpc": "2.0", "id": n, "method": method, "params": p}  # noqa: E731
        a, b, c, d, e = self.talk(ask(1, "server/discover", **meta), ask(2, "tools/list", **meta), ask(3, "initialize", protocolVersion="2025-06-18"),
                                  {"jsonrpc": "2.0", "method": "notifications/initialized"}, ask(4, "tools/list"), "こわれた行")
        self.assertIn("2026-07-28", a["result"]["supportedVersions"])
        self.assertEqual((b["result"]["resultType"], b["result"]["cacheScope"]), ("complete", "public"))
        self.assertEqual(c["result"]["protocolVersion"], "2025-06-18")
        self.assertNotIn("resultType", d["result"])
        self.assertEqual(e["error"]["code"], -32700)
        names = {t["name"] for t in b["result"]["tools"]}
        self.assertEqual(len(names), 6)
        self.assertFalse([n for n in names if "accept" in n or "adopt" in n])
        bad = self.talk(ask(5, "tools/list", _meta={"io.modelcontextprotocol/protocolVersion": "1900-01-01"}), ask(6, "nope"), ask(7, "tools/call", name="nope"))
        self.assertEqual([m["error"]["code"] for m in bad], [-32022, -32601, -32602])

    def test_one_scene_through_the_tools(self):
        self.card(length=[1, 400])
        call = lambda name, **a: self.talk({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": a}})[0]["result"]  # noqa: E731
        self.assertIn("# 執筆", call("zenith_next")["content"][0]["text"])
        self.assertTrue(call("zenith_answer", role="verifier", scene="s", text="{}")["isError"])
        self.assertFalse(call("zenith_answer", role="writer", scene="s", text="朝倉は鍵を渡した。扉が閉まる。")["isError"])
        self.assertIn('"role": "verifier"', call("zenith_next")["content"][0]["text"])
        self.assertTrue(call("zenith_check", scene=3)["isError"])

    def test_the_work_can_be_somewhere_else(self):
        with tempfile.TemporaryDirectory() as plugin:
            server = mcp.Server(Path(plugin))
            self.assertIn("work に渡す", server.call("zenith_status", {})["content"][0]["text"])
            self.assertFalse(server.call("zenith_status", {"work": str(self.root)})["isError"])
            self.assertTrue(server.call("zenith_status", {"work": "w"})["isError"])


class Duel(unittest.TestCase):
    def test_only_consistent_wins_count(self):
        good, bad = "　朝倉は鍵を渡した。袖で拭いてから、渡した。", "　朝倉は鍵を渡した。とても悲しかった。"

        def fair(prompt):
            x = prompt.split("<稿X>\n")[1].split("\n</稿X>")[0]
            return json.dumps({"winner": "X" if "袖" in x else "Y", "margin": 2, "x": {"best": x[:12]}, "y": {}, "reason": ""}, ensure_ascii=False)

        self.assertEqual(duel.compare("依頼", good, bad, fair)["winner"], "a")
        self.assertEqual(duel.compare("依頼", bad, good, fair)["winner"], "b")
        lazy = duel.compare("依頼", good, bad, lambda _: '{"winner": "X"}')
        self.assertEqual(lazy["winner"], "split")
        self.assertEqual(duel.tally([lazy])["first_seen_wins"], 1.0)

    def test_the_key_is_not_on_the_sheet(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            paths = duel.lay(folder, "依頼", "　甲の稿。", "　乙の稿。")
            for n, path in enumerate(paths, 1):
                self.assertNotIn("order", Path(path).read_text(encoding="utf-8"))
                (folder / f"duel.r{n}.judge.answer.json").write_text('{"winner": "tie"}', encoding="utf-8")
            self.assertEqual(duel.collect(folder)["winner"], "tie")


class Ballot(unittest.TestCase):
    def setUp(self):
        self.box = tempfile.TemporaryDirectory()
        self.addCleanup(self.box.cleanup)
        self.root = Path(self.box.name)
        for name, text in (("旧.txt", "　甲の稿。</script>\n"), ("新.txt", "　乙の稿。\n")):
            (self.root / name).write_text(text, encoding="utf-8")
        self.made = ballot.make(self.root / "用紙", [(self.root / "旧.txt", self.root / "新.txt")], "読み<くらべ")
        self.key = json.loads((self.root / "用紙/鍵.json").read_text(encoding="utf-8"))
        self.code = {c["side"]: code for code, c in self.key["pairs"]["1"].items()}

    def vote(self, voter, pick, **more):
        return json.dumps(dict(ballot=self.key["ballot"], voter=voter, votes=[dict(dict(pair="1", pick=self.code.get(pick, pick), first=self.code["a"], known=False, note="", seconds=[60, 60]), **more)]), ensure_ascii=False)

    def count(self, *lines):
        (self.root / "票.txt").write_text("\n".join(lines), encoding="utf-8")
        return ballot.count(self.root / "用紙", [self.root / "票.txt"])

    def test_the_paper_does_not_tell_who_wrote_what(self):
        page = (self.root / "用紙/読みくらべ.html").read_text(encoding="utf-8")
        for word in ("旧.txt", "新.txt", "読み<くらべ", "稿。</script>"):
            self.assertNotIn(word, page)
        data = json.loads(page.split('id="data">')[1].split("</script>")[0])
        self.assertEqual([sorted(d) for d in data["pairs"][0]["drafts"]], [["code", "text"]] * 2)
        self.assertNotIn("http", page)
        with self.assertRaises(ZenithError):
            ballot.make(self.root / "用紙", [(self.root / "旧.txt", self.root / "新.txt")])

    def test_votes_are_counted_with_care(self):
        r = self.count(self.vote("p", "b"), self.vote("p", "a"), self.vote("q", "same"), self.vote("r", "a", known=True), self.vote("s", "b", note="終わりの札"), "ありがとう", self.vote("t", "a").replace(self.key["ballot"], "ffff"))
        self.assertEqual((r["a"], r["b"], r["same"], r["readers"], len(r["left"])), (0, 2, 1, 4, 4))
        self.assertEqual((r["reading"], r["chance"], r["first_shown"]), ("この票数では、差があるとは言えない", 0.5, 0.0))
        self.assertEqual(r["notes"], [dict(pair="1", side="b", note="終わりの札")])
        self.assertEqual(self.count(*(self.vote(str(n), "b") for n in range(6)))["reading"], "差があると言ってよい")
        self.assertEqual((ballot.chance(9, 3), ballot.chance(10, 2), ballot.chance(0, 0)), (0.146, 0.039, None))

    def test_command(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(run(["duel", "ballot", str(self.root / "旧.txt"), str(self.root / "新.txt"), "--out", str(self.root / "二")]), 0)
            (self.root / "依頼.txt").write_text("短い場面", encoding="utf-8")
            self.assertEqual(run(["duel", "lay", str(self.root / "旧.txt"), str(self.root / "新.txt"), "--ask", str(self.root / "依頼.txt"), "--out", str(self.root / "机")]), 0)
        self.assertTrue((self.root / "二/鍵.json").exists() and (self.root / "机/duel.r2.judge.md").exists())


if __name__ == "__main__":
    unittest.main()
