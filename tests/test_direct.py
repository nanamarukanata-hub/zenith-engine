import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from tests.test_store import Base, cli
from zenith_engine.base import ZenithError, save
from zenith_engine.connect import mcp
from zenith_engine.direct import desk, flow, learn, tickets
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


class WorldRules(Base):
    """期間と場所の付いた、世界の禁じ手。"""

    def test_only_while_it_holds(self):
        save(self.root / "canon/rules.json", {"rules": [dict(id="no-magic", say="鐘が鳴るまで、魔法は使えない。", ban=["魔法"], since="2", until="3", hard=True),
                                                        dict(id="hush", say="書庫では声を張らない。", ban=["怒鳴"], places=["書庫"])]})
        from zenith_engine.check import inspect
        from zenith_engine.direct.tickets import writer
        body = "　朝倉は鍵を渡した。魔法の火がともり、番場が怒鳴った。"
        for at, where, want in (([1, 1], "港", set()), ([2, 1], "港", {"rule_broken"}), ([3, 9], "書庫の奥", {"rule_broken", "house_rule"}), ([4, 1], "書庫", {"house_rule"})):
            card = self.card("w", at=at, place=where, length=[1, 900])
            work = Work(self.root)
            self.assertEqual(want, {f["rule"] for f in inspect(work, card, body)["findings"]} & {"rule_broken", "house_rule"}, (at, where))
            self.assertEqual("rule_broken" in want, "魔法は使えない" in writer(work, card))
        save(self.root / "canon/rules.json", {"rules": [dict(id="x", say="x", since="いつか")]})
        with self.assertRaises(ZenithError):
            Work(self.root)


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
        self.assertEqual(len(names), 13)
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

    def test_voice_and_lore(self):
        def call(name, **a):
            got = self.talk({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": a}})[0]["result"]
            return got["isError"], got["content"][0]["text"]
        self.assertEqual([call(n, **a)[0] for n, a in (("zenith_voice", {"who": "朝倉"}), ("zenith_lore", {"who": "朝倉"}))], [True] * 2)
        row = dict(characterId="a", character="朝倉", work="前の本", scene="港", source="x:1")
        (self.root / "lines").mkdir()
        (self.root / "lines/x.jsonl").write_text("".join(json.dumps(dict(row, text=t), ensure_ascii=False) + "\n" for t in ["俺が行く。あんたは残れ。"] * 3 + ["俺は船が嫌いだ。"] * 30), encoding="utf-8")
        (self.root / "lore").mkdir()
        (self.root / "lore/x.jsonl").write_text(json.dumps(dict(id="n", kind="never", work="前の本", who="朝倉", text="海に入らない", source="x:1"), ensure_ascii=False) + "\n", encoding="utf-8")
        bad, text = call("zenith_voice", who="朝倉", scene="港で別れる")
        self.assertFalse(bad, text)
        self.assertIn("一人称：俺", text)
        self.assertIn("一人称", call("zenith_voice_check", text="朝倉「私が行きます」\n朝倉「私は平気です」\n朝倉「私も」")[1])
        self.assertIn("海に入らない", call("zenith_lore", who="朝倉")[1])
        self.assertIn("lore_never", call("zenith_lore_check", text="　朝倉は海に入った。", pov="朝倉")[1])
        self.assertIn("引数は text・who・pov・work", call("zenith_lore_check")[1])

    def test_the_work_can_be_somewhere_else(self):
        with tempfile.TemporaryDirectory() as plugin:
            server = mcp.Server(Path(plugin))
            self.assertIn("work に渡す", server.call("zenith_status", {})["content"][0]["text"])
            self.assertFalse(server.call("zenith_status", {"work": str(self.root)})["isError"])
            self.assertTrue(server.call("zenith_status", {"work": "w"})["isError"])


class Duel(unittest.TestCase):
    TEXTS = ("　朝倉は、受け取った鍵を袖で二度拭いてから、黙って真島の手のひらへ置いた。", "　朝倉は鍵を渡した。それはとても悲しいことだったと、朝倉は心の底から思った。",
             "　真島は鍵を受け取り、数を確かめるふりをして、窓の外の車を一台ずつ見ていた。", "　鍵は渡された。空はどこまでも青く、二人の新しい朝が、静かに始まろうとしていた。")

    def judge(self, points, **more):
        """稿の中身で決まる点を付ける判定役。引用は、本文の頭から取る。"""
        def call(prompt):
            out = {}
            for name in "XYZW":
                if f"<稿{name}>" not in prompt:
                    continue
                body = prompt.split(f"<稿{name}>\n")[1].split(f"\n</稿{name}>")[0]
                side = self.TEXTS.index(body)
                out[name] = dict(broken=more.get("broken", {}).get(side, []), faults=more.get("faults", {}).get(side, []),
                                 points={k: dict(quote=more.get("quote") or body[1:20], point=points[side]) for k, _, _ in tickets.goals()})
            return json.dumps(out, ensure_ascii=False)
        return call

    def test_only_consistent_wins_count(self):
        self.assertEqual(duel.compare("依頼", self.TEXTS[:2], self.judge([4, 2]))["winner"], "a")
        self.assertEqual(duel.compare("依頼", self.TEXTS[:2], self.judge([2, 4]))["winner"], "b")
        shape = {k: dict(quote="", point=1) for k, _, _ in tickets.goals()}
        lazy = duel.compare("依頼", self.TEXTS[:2], lambda _: json.dumps({"X": dict(points={k: dict(v, point=2) for k, v in shape.items()}), "Y": dict(points=shape)}))
        self.assertEqual((lazy["winner"], lazy["rank"]), ("split", {"a": 1, "b": 1}))
        self.assertEqual(duel.tally([lazy])["first_seen_wins"], 1.0)

    def test_four_drafts_are_ranked(self):
        r = duel.compare("依頼", self.TEXTS, self.judge([3, 1, 5, 3]))
        self.assertEqual((r["rank"], r["winner"]), ({"a": 2, "b": 4, "c": 1, "d": 2}, "c"))
        self.assertEqual(sorted(r["votes"][0]["drafts"]), ["a", "b", "c", "d"])
        self.assertEqual(duel.agree(r["rank"], {"a": 2, "b": 3, "c": 1, "d": 3}), (4, 5))
        first, second = (s["order"] for s in duel.sheets("依頼", *self.TEXTS))
        self.assertEqual(first, second[::-1])

    def test_points_need_proof(self):
        """本文に無い引用の点は認めない。傷を挙げた項目は、最低線を超えない。約束を破った稿は、点が高くても下。"""
        self.assertEqual(duel.compare("依頼", self.TEXTS[:2], self.judge([5, 3], quote="どこにも書いていない一文です"))["rank"], {"a": 1, "b": 1})
        top = tickets.goals()[0][0]
        r = duel.compare("依頼", self.TEXTS[:2], self.judge([5, 5], faults={0: [dict(item=top, quote=self.TEXTS[0][1:20], why="")], 1: [dict(item=top, quote="書いていない傷の引用です", why="")]}))
        self.assertEqual([r["votes"][0]["drafts"][s]["points"][top] for s in "ab"], [3, 5])
        self.assertEqual(duel.compare("依頼", self.TEXTS[:2], self.judge([5, 3], broken={0: [dict(what="終点まで書いていない", quote="")]}))["rank"], {"a": 2, "b": 1})
        with self.assertRaises(ZenithError):
            duel.compare("依頼", self.TEXTS[:2], lambda _: '{"X": {"points": {}}}')

    def test_the_key_is_not_on_the_sheet(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            for n, path in enumerate(duel.lay(folder, "依頼", *self.TEXTS[:3]), 1):
                page = Path(path).read_text(encoding="utf-8")
                self.assertNotIn("order", page)
                (folder / f"duel.r{n}.judge.answer.json").write_text(self.judge([3, 3, 3])(page), encoding="utf-8")
            self.assertEqual(duel.collect(folder)["rank"], {"a": 1, "b": 1, "c": 1})

    def test_writer_judge_and_review_share_the_goals(self):
        self.assertEqual([w for *_, w in tickets.goals()], [2, 2, 1, 1, 1, 1])
        review = (ROOT / "skills/zenith-engine/references/revision.md").read_text(encoding="utf-8")
        sheet = duel.sheets("依頼", *self.TEXTS[:2])[0]["prompt"]
        for name, say, _ in tickets.goals():
            self.assertIn(f"| {name}", review)
            self.assertIn(f"{name}", sheet)
            self.assertIn(say, sheet)


class Ballot(unittest.TestCase):
    def setUp(self):
        self.box = tempfile.TemporaryDirectory()
        self.addCleanup(self.box.cleanup)
        self.root = Path(self.box.name)
        for name, text in (("s.旧.txt", "　甲の稿。</script>\n"), ("s.新.txt", "　乙の稿。\n"), ("s.素.txt", "　丙の稿。\n")):
            (self.root / name).write_text(text, encoding="utf-8")
        self.files = [self.root / f"s.{x}.txt" for x in ("旧", "新", "素")]
        self.made = ballot.make(self.root / "用紙", [self.files], "読み<くらべ", "2つは短編です。")
        self.key = json.loads((self.root / "用紙/鍵.json").read_text(encoding="utf-8"))
        self.code = {c["arm"]: code for code, c in self.key["sets"]["1"].items()}

    def vote(self, voter, old, new, bare, **more):
        rank = {self.code["旧"]: old, self.code["新"]: new, self.code["素"]: bare}
        return json.dumps(dict(ballot=self.key["ballot"], voter=voter, votes=[dict(dict(set="1", rank=rank, first=self.code["旧"], known=False, note="", seconds=[60, 60, 60]), **more)]), ensure_ascii=False)

    def count(self, *lines):
        (self.root / "票.txt").write_text("\n".join(lines), encoding="utf-8")
        return ballot.count(self.root / "用紙", [self.root / "票.txt"])

    def test_the_paper_does_not_tell_who_wrote_what(self):
        page = (self.root / "用紙/読みくらべ.html").read_text(encoding="utf-8")
        for word in ("旧", "新.txt", "素", "読み<くらべ", "稿。</script>", str(self.root)):
            self.assertNotIn(word, page)
        data = json.loads(page.split('id="data">')[1].split("</script>")[0])
        self.assertEqual([sorted(d) for d in data["sets"][0]["drafts"]], [["code", "text"]] * 3)
        self.assertEqual(data["note"], "2つは短編です。")
        self.assertNotIn("http", page)
        with self.assertRaises(ZenithError):
            ballot.make(self.root / "用紙", [self.files])

    def test_votes_are_counted_with_care(self):
        r = self.count(self.vote("p", 2, 1, 3), self.vote("p", 1, 2, 3), self.vote("q", 1, 1, 2), self.vote("r", 1, 2, 3, known=True), self.vote("s", 3, 1, 2, note="終わりの札"),
                       "ありがとう", self.vote("t", 1, 2, 3).replace(self.key["ballot"], "ffff"), self.vote("u", 1, 2, 9))
        self.assertEqual((r["readers"], len(r["left"]), r["first_shown"]), (5, 5, 0.0))
        row = next(v for v in r["versus"] if {v["a"], v["b"]} == {"旧", "新"})
        self.assertEqual((row["a"], row["a_wins"], row["b_wins"], row["same"], row["chance"], row["reading"]), ("新", 2, 0, 1, 0.5, "この票数では、差があるとは言えない"))
        self.assertEqual([v["note"] for v in r["sets"][0]["votes"]], ["", "", "終わりの札"])
        self.assertEqual(self.count(*(self.vote(str(n), 2, 1, 3) for n in range(6)))["versus"][0]["reading"], "差があると言ってよい")
        self.assertEqual((ballot.chance(9, 3), ballot.chance(10, 2), ballot.chance(0, 0)), (0.146, 0.039, None))

    def test_command(self):
        a, b, c = map(str, self.files)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(run(["duel", "ballot", a, b, c, "/", b, c, "--out", str(self.root / "二")]), 0)
            (self.root / "依頼.txt").write_text("短い場面", encoding="utf-8")
            self.assertEqual(run(["duel", "lay", a, b, "--ask", str(self.root / "依頼.txt"), "--out", str(self.root / "机")]), 0)
        self.assertEqual([len(s) for s in json.loads((self.root / "二/鍵.json").read_text(encoding="utf-8"))["sets"].values()], [3, 2])
        self.assertTrue((self.root / "机/duel.r2.judge.md").exists())


if __name__ == "__main__":
    unittest.main()
