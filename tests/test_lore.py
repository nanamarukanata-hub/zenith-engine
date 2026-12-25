"""原作資料の読み込み、束、照合、食い違いの点検。"""
import importlib.util
import json
import unittest

from test_store import ROOT, Base, cli
from zenith_engine.base import ZenithError, load, save
from zenith_engine.check import claims, inspect
from zenith_engine.direct.tickets import writer
from zenith_engine.lore import audit, book, pack
from zenith_engine.lore.gather import gather
from zenith_engine.lore.match import alone, positive
from zenith_engine.store import View, Work
from zenith_engine.store.timeline import ended, point, reached, stage, tick

SAMPLE = ROOT / "evals/lore"


def rows(kind="event", work="海の本", **kw):
    return dict(id=kw.pop("id", f"{kind}-{len(kw)}-{abs(hash(tuple(sorted((k, str(v)) for k, v in kw.items()))))}"), kind=kind, work=work, **{"class": "official"}, **kw)


class Clocks(unittest.TestCase):
    def test_points(self):
        self.assertEqual([point(x) for x in (12, "第12話", "第4章 第2節", "Ver.2.1", "二十三話", "", None)], [(12,), (12,), (4, 2), (2, 1), (23,), None, None])
        with self.assertRaises(ZenithError):
            point("終盤")
        self.assertTrue(reached(point("第4章 第9節"), point("第4章")))       # 4章までと言えば、4章の終わりまで
        self.assertFalse(reached(point("第5章"), point("第4章 第9節")))
        self.assertFalse(ended(point("第4章"), point("第4章 第9節")))
        self.assertTrue(ended(point("第4章"), point("第5章")))
        self.assertEqual(tick({"at": "第3話", "ver": "漫画版"}), ((3,), "漫画版", "第3話"))
        with self.assertRaisesRegex(ZenithError, "at と ver"):
            tick({"when": 3})

    def test_a_padded_decimal_is_refused(self):
        """3.05 と 3.5 は、数にすると同じになる。黙って取り違えず、理由を示して断る。"""
        for bad in ("3.05", "第3.05話", 3.05, "Ver.2.01"):
            with self.assertRaisesRegex(ZenithError, "区別できない"):
                point(bad)
        self.assertEqual([point(x) for x in ("第05話", "2026.05.12", "3.5", "3.10", "第3話 第05節", "2026.05")], [(5,), (2026, 5, 12), (3, 5), (3, 10), (3, 5), (2026, 5)])

    def test_stage(self):
        for at, now, want in (("第3話", "第3話", "in"), ("第3話 第9節", "第3話", "in"), ("第9話", "第3話", "later"), ("2", "3.5", "in"), ("3.6", "3.5", "later"), ("3", "3.5", "unsure"), ("第3話", "第3話 第5節", "unsure"),
                              ("", "第3話", "unsure"), (None, "第3話", "unsure"), ("終盤", "第3話", "unsure"), ("3.05", "3.5", "unsure"), ("第2巻", "第12話", "unsure"), ("第2巻 第1話", "第3巻 第1章", "in"), ("Ep.9", "第12話", "in"),
                              ("第1話〜第3話", "第5話", "in"), ("第3話〜第9話", "第5話", "unsure"), ("第7話から第9話", "第5話", "later"), ("二十三話", "第12話", "later"), ("", "", "in"), ("第9話", None, "in")):
            self.assertEqual(stage(at, now), want, (at, now))


class Reading(Base):
    def put(self, name, body):
        path = self.root.parent / name
        path.write_text(body, encoding="utf-8")
        return path

    def test_tables_in_either_language(self):
        a = self.put("呼称.csv", "話者,相手,呼び方,時点,出典\n汐里,灯真,灯真くん,第1話〜第3話,第1話\n汐里,灯真,灯真,第4話,第4話\n")
        b = self.put("ties.tsv", "\ufefffrom\tto\trelationship_status\tevidence_id\n汐里\t灯真\t幼なじみ\t第1話\n")
        c = self.put("facts.md", "# 能力\n\n| 人物 | 能力 | 制約 | 解禁 |\n|---|---|---|---|\n| 灯真 | 潮読み | 満月の夜だけ | 第2話 |\n\n# 禁じ手\n\n| 人物 | 禁じ手 |\n|---|---|\n| 汐里 | 嘘をつかない |\n")
        found, left, _ = gather([a, b, c], "海の本")
        self.assertEqual(left, [])
        self.assertEqual([r["kind"] for r in found], ["call", "call", "tie", "power", "never"])
        self.assertEqual((found[0]["at"], found[0]["until"]), ("第1話", "第3話"))
        self.assertEqual((found[3]["say"], found[3]["limit"]), ("潮読み", "満月の夜だけ"))
        self.assertEqual({r["work"] for r in found}, {"海の本"})

    def test_a_person_sheet_splits_into_rows(self):
        path = self.put("人物.json", json.dumps({"title": "海の本", "登場人物": {"汐里": {"一人称": "あたし", "年齢": "16歳", "呼称": {"灯真": "灯真くん"}, "禁じ手": ["嘘をつかない"]}}}, ensure_ascii=False))
        found, left, _ = gather([path])
        self.assertEqual(left, [])
        self.assertEqual({(r["kind"], r.get("attr"), r.get("say") or r.get("text")) for r in found},
                         {("person", None, None), ("fact", "年齢", "16歳"), ("call", None, "灯真くん"), ("never", None, "嘘をつかない")})

    def test_nothing_is_dropped_silently(self):
        path = self.put("x.jsonl", '{"話者": "汐里", "相手": "灯真"}\n壊れた行\n{"出来事": "堤防が切れる", "時点": 5, "出典": "第5話"}\n{"出来事": "堤防が切れる", "時点": 5, "出典": "設定集 p.12"}\n')
        found, left, _ = gather([path], "海の本")
        self.assertEqual(len(left), 2)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["src"], "第5話／設定集 p.12")     # 同じ中身の行は1つにし、根拠だけを足す


class Matching(unittest.TestCase):
    def test_broken_rule_as_an_act(self):
        for ban, act in {"海に入らない": "海に入る", "酒を飲まない": "酒を飲む", "茶を飲みません": "茶を飲む", "嘘をつかぬ": "嘘をつく", "謝罪しない": "謝罪する", "話しません": "話す", "約束を破るまい": "約束を破る",
                         "無断外泊は禁止": "無断外泊する", "夜に出歩くのは禁止": "夜に出歩く", "手袋を外してはいけない": "手袋を外して", "泳ぐことはできない": "泳ぐ", "陽気": None}.items():
            self.assertEqual(positive(ban), act, ban)

    def test_floor(self):
        """仕込んだ傷の検出と、正しい稿での誤報。割ったら、照合を直す。"""
        spec = importlib.util.spec_from_file_location("lore_run", SAMPLE / "run.py")
        run = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(run)
        found, quiet = run.planted()
        for split in ("dev", "holdout"):
            bad = [r for r in found if r["split"] == split and r["kind"] != "clean"]
            clean = [r for r in found if r["split"] == split and r["kind"] == "clean"]
            self.assertGreaterEqual(sum(r["hit"] for r in bad) / len(bad), .9, split)
            self.assertLessEqual(sum(len(r["found"]) for r in clean) / sum(r["sentences"] for r in clean), .05, split)
        self.assertEqual(set(quiet.values()), {0})

    def test_saying_it_is_not_so(self):
        lore = book.Lore([rows("person", who="汐里", id="p1"), rows("person", who="灯真", id="p2"), rows(text="堤防が切れる", at="第5話", id="e")], {"海の本": "第3話"})
        look = lambda body: {f[0] for f in alone(lore, body, ["汐里", "灯真"], "汐里")[1]}  # noqa: E731
        self.assertEqual(look("　堤防が切れてから、三日がたっていた。"), {"lore_early"})
        self.assertEqual(look("　堤防は切れなかった。汐里は土のうを数えた。"), set())
        self.assertEqual(look("　もし堤防が切れたら、この家も流される。"), set())
        self.assertEqual(look("「堤防が切れるって噂だよ」と灯真が言った。"), set())
        self.assertEqual(look("　汐里は、堤防の上を歩いた。糸が切れている。"), set())

    def test_source_that_says_no(self):
        """資料の行が打ち消しなら、同じ打ち消しがそのことになる。"""
        lore = book.Lore([rows("person", who="汐里", id="p1"), rows(text="汐里は目が見えない", at="第5話", id="e")], {"海の本": "第3話"})
        look = lambda body: {f[0] for f in alone(lore, body, ["汐里"], "汐里")[1]}  # noqa: E731
        self.assertEqual(look("　汐里は、もう目が見えない。"), {"lore_early"})
        self.assertEqual(look("　汐里の目に、灯台の明かりが見えた。"), set())

    def test_version_and_what_if(self):
        base = [rows("person", who="汐里", id="p1"), rows(text="汐里が島を出る", at="第2話", ver="漫画版", id="m"), dict(rows(text="汐里が灯台守になる", id="i", ver="夏の分岐"), **{"class": "if"})]
        look = lambda clock, body: {f[0] for f in alone(book.Lore(base, {"海の本": clock}), body, ["汐里"], "汐里")[1]}  # noqa: E731
        self.assertEqual(look("第1話", "　汐里は島を出た。"), {"lore_early"})
        self.assertEqual(look({"at": "第1話", "ver": "アニメ版"}, "　汐里は島を出た。"), set())       # 選んだ版の話ではない
        self.assertEqual(look("第1話", "　汐里は灯台守になった。"), {"lore_unsure"})
        self.assertEqual(look({"at": "第1話", "ver": "夏の分岐"}, "　汐里は灯台守になった。"), set())


class Clashing(unittest.TestCase):
    def clash(self, *more):
        return audit.clashes(book.Lore([dict(r, id=f"r{n}") for n, r in enumerate(more)], {"海の本": "第9話"}))

    def test_real_conflicts(self):
        self.assertTrue(self.clash(rows("fact", who="汐里", attr="年齢", say="16歳"), rows("fact", who="汐里", attr="年齢", say="17歳")))
        self.assertTrue(self.clash(rows(text="堤防が切れる", at="第5話"), rows(text="堤防が決壊して切れた", at="第7話")))
        self.assertTrue(self.clash(rows("tie", who="汐里", to="灯真", say="先輩"), rows("tie", who="灯真", to="汐里", say="先輩")))
        self.assertTrue(self.clash(rows("person", who="灯真", at="第6話"), rows(text="灯真が港に着く", at="第2話")))

    def test_not_conflicts(self):
        self.assertFalse(self.clash(rows("fact", who="汐里", attr="年齢", say="16歳"), rows("fact", who="汐里", attr="年齢", say="十六歳")))
        self.assertFalse(self.clash(rows("fact", who="汐里", attr="年齢", say="16歳", ver="漫画版"), rows("fact", who="汐里", attr="年齢", say="17歳", ver="アニメ版")))
        self.assertFalse(self.clash(rows("fact", who="汐里", attr="年齢", say="16歳", until="第3話"), rows("fact", who="汐里", attr="年齢", say="17歳", at="第4話")))
        self.assertFalse(self.clash(rows("call", who="汐里", to="灯真", say="灯真くん", until="第3話"), rows("call", who="汐里", to="灯真", say="灯真", at="第4話")))
        self.assertFalse(self.clash(rows("tie", who="汐里", to="灯真", say="先輩"), rows("tie", who="灯真", to="汐里", say="後輩")))


class InTheWork(Base):
    """作品フォルダの中で、執筆票・検査・確認票まで通す。"""

    def setUp(self):
        super().setUp()
        save(self.root / "zenith.json", dict(load(self.root / "zenith.json"), clocks={"海の本": "第3話"}))
        found = [rows("person", who="朝倉", id="p1", self=["あたし"]), rows("person", who="番場", id="p2"), rows("call", who="朝倉", to="番場", say="番場さん", id="c1"),
                 rows("power", who="番場", say="潮読み", text="潮の満ち引きを言い当てる", limit="満月の夜だけ", id="w1"), rows("never", who="朝倉", text="海に入らない", id="n1"),
                 rows(text="港の倉庫が燃える", at="第2話", id="e1"), rows(text="灯台が倒れる", at="第8話", id="e2"), rows(text="番場は密輸をしている", at="第1話", known=["番場"], id="e3")]
        (self.root / "lore").mkdir()
        (self.root / "lore/海の本.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in found), encoding="utf-8")
        self.scene = self.card(goal="燃えた港の倉庫で、鍵を渡す")

    def test_ticket_carries_what_is_known_now_and_nothing_else(self):
        made = writer(self.work, self.scene)
        for part in ("番場を「番場さん」", "潮読み", "満月の夜だけ", "海に入らない", "港の倉庫が燃える"):
            self.assertIn(part, made)
        for part in ("灯台が倒れる", "密輸"):
            self.assertNotIn(part, made)

    def test_draft_is_checked(self):
        rules = lambda body: {f["rule"] for f in inspect(self.work, self.scene, body)["findings"] if f["rule"].startswith("lore_")}  # noqa: E731
        self.assertEqual(rules("　朝倉は、番場に鍵を渡した。倉庫の焼け跡から、まだ煙が出ている。\n\n　扉が閉まる。"), set())
        self.assertEqual(rules("　灯台が倒れた翌朝、朝倉は番場に鍵を渡した。\n\n　扉が閉まる。"), {"lore_early"})
        self.assertEqual(rules("　朝倉は海に入った。番場に鍵を渡した。\n\n　扉が閉まる。"), {"lore_never"})
        self.assertEqual(rules("　番場は密輸をしている男だ。朝倉は鍵を渡した。\n\n　扉が閉まる。"), {"lore_unaware"})

    def test_sheet_asks_what_the_machine_cannot_see(self):
        body = "　灯台はもう、海へ横たわっている。朝倉は番場に鍵を渡した。\n\n　扉が閉まる。"
        asked = {i["id"]: i["ask"] for i in claims.sheet(self.work, self.scene, body, View(self.work, self.scene))["items"]}
        self.assertIn("灯台が倒れる", asked["lore-early"])
        self.assertIn("海に入らない", asked["lore:a"])
        said = [{"id": k, "answer": "yes", "quote": "灯台はもう、海へ横たわっている"} if k == "lore-early" else {"id": k, "answer": "conflict", "quote": "朝倉は番場に鍵を渡した"} for k in ("lore-early", "lore:a")]
        found = {f["rule"] for f in claims.judge(self.work, self.scene, body, {"answers": said})["findings"]}
        self.assertLessEqual({"lore_early", "lore_never"}, found)

    def test_settled_calls_stay_with_the_people_table(self):
        save(self.root / "canon/a.json", {"people": {"a": {"name": "朝倉", "calls": {"b": "番場"}}, "b": {"name": "番場"}, "c": {"name": "千秋"}}, "stock": {"key": {"name": "鍵", "count": 3}}})
        work = Work(self.root)
        found = inspect(work, work.card("s"), "「番場、これを」と朝倉は言った。鍵を渡した。\n\n　扉が閉まる。")["findings"]
        self.assertFalse([f for f in found if f["rule"] == "lore_call"])

    def test_game_script_is_checked(self):
        save(self.root / "zenith.json", dict(load(self.root / "zenith.json"), form="game"))
        self.card(goal="鍵を渡す")
        body = "== s\n灯台が倒れてから、三日。鍵を渡した。\n番場「助かる」\n扉が閉まる。\n=> END 終わり\n"
        self.assertIn("lore_early", {f["rule"] for f in inspect(self.work, self.work.card("s"), body)["findings"]})

    def test_an_event_that_cannot_be_ordered_is_only_counted(self):
        """上限が第3話 第5節の時、「第3話」とだけ書いた出来事は、もう起きたか決められない。"""
        table = [rows(id="e", at="第3話", text="橋が落ちる"), rows(id="f", at="第2話", text="市場に雪が降る"), rows("call", id="c", at="第3話", who="甲", to="乙", say="おまえ"), rows("person", id="p", who="甲")]
        lore = book.Lore(table, {"海の本": "第3話 第5節"})
        self.assertEqual([lore.phase(r) for r in lore.rows], ["unsure", "now", "now", "now"])
        made = pack.bundle(lore, ["甲"], scene="橋と市場")
        self.assertIn("もう起きたか決められない 1件", made)
        self.assertNotIn("橋が落ちる", made)
        self.assertIn("雪が降る", made)
        self.assertEqual(book.Lore(table, {"海の本": "第3話"}).phase(lore.rows[0]), "now")

    def test_canon_facts_take_the_same_clock(self):
        save(self.root / "canon/c.json", {"sources": {"o": {"kind": "official", "origin": "本", "locator": "3話"}, "p": {"kind": "archive", "origin": "別の本", "locator": "p.4"}},
                                          "facts": [{"id": "early", "text": "港に市が立つ。", "layer": "canon", "work": "海の本", "from": "第2話", "sources": ["o", "p"]},
                                                    {"id": "late", "text": "市は焼ける。", "layer": "canon", "work": "海の本", "from": "第7話", "sources": ["o", "p"]}]})
        work = Work(self.root)
        view = View(work, work.card("s"))
        self.assertIn("early", view.active)
        self.assertEqual(view.dropped["late"], "out_of_time")

    def test_commands(self):
        table = self.root.parent / "出来事.csv"
        table.write_text("時点,出来事,区分,出典\n第2話,市場に雪が降る,公式,第2話\n第9話,橋が落ちる,公式,第9話\n", encoding="utf-8")
        code, out, _ = cli("--work", str(self.root), "lore", "gather", str(table), "--title", "雪の本")
        self.assertEqual(code, 0)
        self.assertIn("clocks", out)                         # 時点の決め忘れを知らせる
        self.assertTrue((self.root / "lore/雪の本.jsonl").is_file())
        code, _, err = cli("--work", str(self.root), "lore", "gather", str(table), "--title", "雪の本")
        self.assertEqual((code, "もうある" in err), (2, True))
        code, out, _ = cli("--work", str(self.root), "lore", "pack", "--who", "朝倉", "--who", "番場", "--pov", "朝倉", "--at", "雪の本=第3話")
        self.assertEqual(code, 0)
        self.assertIn("この時点より先 2件、視点人物が知らない 1件", out)
        self.assertNotIn("橋が落ちる", out)
        draft = self.root.parent / "稿.txt"
        draft.write_text("　橋が落ちたので、朝倉は遠回りをした。\n", encoding="utf-8")
        code, out, _ = cli("lore", "check", str(draft), "--file", str(table), "--title", "雪の本", "--at", "第3話")
        self.assertIn("lore_early", out)
        code, out, _ = cli("lore", "find", "橋", "--file", str(table), "--title", "雪の本", "--at", "第3話", "--json")
        self.assertEqual(json.loads(out)["found"][0]["いま"], "まだ先")
        code, out, _ = cli("lore", "audit", "--file", str(table), "--title", "雪の本", "--json")
        self.assertEqual(json.loads(out)["食い違い"], [])
        code, _, err = cli("lore", "pack", "--file", str(table), "--title", "雪の本", "--who", "いない人")
        self.assertEqual((code, "いない人" in err), (2, True))


class Speed(unittest.TestCase):
    def test_big_source(self):
        """数千行の資料でも、待たされない。"""
        import time
        found = [rows("person", who=f"人物{n}番", id=f"p{n}") for n in range(200)]
        found += [rows(text=f"人物{n % 200}番が第{n}倉庫の鍵を盗む", at=str(n // 10 + 1), id=f"e{n}") for n in range(1500)]
        lore = book.Lore(found, {"海の本": 100})
        body = "\n".join(f"　人物{n}番は第{n * 7}倉庫の前で足を止めた。鍵は盗まれていない。" for n in range(60))
        start = time.perf_counter()
        alone(lore, body, ["人物1番", "人物2番"], "人物1番")
        pack.bundle(lore, ["人物1番", "人物2番"], "人物1番", "倉庫の鍵")
        audit.clashes(lore)
        self.assertLess(time.perf_counter() - start, 5)


if __name__ == "__main__":
    unittest.main()
