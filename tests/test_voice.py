import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests.test_store import Base, cli
from zenith_engine.base import ZenithError, load, save
from zenith_engine.check import inspect
from zenith_engine.direct.tickets import writer
from zenith_engine.recall.lines import Lines
from zenith_engine.script.read import KINDS
from zenith_engine.store import Work
from zenith_engine.store.commit import accept, put
from zenith_engine.store.rights import add
from zenith_engine.voice.book import Book, make, of
from zenith_engine.voice.gather import accepted, ask, gather, suggest
from zenith_engine.voice.match import Match
from zenith_engine.voice.pack import bundle, card, report
from zenith_engine.voice.pick import pick
from zenith_engine.voice.profile import Guess, ending, polite, traits

ROOT = Path(__file__).resolve().parents[1]
ZENITH = ROOT / "skills/zenith-engine/scripts/zenith.py"
HARU = ["断るよ。看板はもう下ろした。", "俺は時計屋だ。医者じゃない。", "……好きにしな。", "トワ、その手を放せ。", "雨だな。今日は客が来ない。", "そいつは直らないぜ。", "俺に聞くなよ。",
        "ねじを巻けば動く。それだけだ。", "トワ、茶でも飲むか。", "まったく、几帳面だな。", "俺の店だ。好きにやるさ。", "知らないね。", "あの時計は、親父が最後に直した一台だ。売り物じゃない。"]
TOWA = ["では、明日また参ります。", "わたくしは記録を確かめに来ました。", "ハルさん、嘘はいけません。", "恐れ入ります。すぐに済みます。", "ええ、承知しております。", "ハルさんが直してくださったのですね。",
        "わたくしには、そう見えません。", "失礼いたします。", "ハルさん、時計が遅れています。", "ご冗談を。", "規則ですので。", "わたくしがお持ちします。", "お茶をいただきます。"]


def rows(times=4, work="灯の町"):
    out = []
    for n in range(times):
        for a, b in zip(HARU, TOWA, strict=True):
            out += [dict(characterId="haru", character="ハル", work=work, scene=f"{n}", source=f"{len(out)}", text=a),
                    dict(characterId="towa", character="トワ", work=work, scene=f"{n}", source=f"{len(out) + 1}", text=b)]
    return out


class Profile(unittest.TestCase):
    def test_endings_and_politeness(self):
        for said, name in {"行くぜ": "ぜ", "そうですわ": "わ・わよ", "知らんのう": "じゃ・のう", "行くのだ": "のだ", "どうぞ": None, "それじゃ": None, "ほんまやで": "関西",
                           "そうかしら": "かしら", "参ります": "敬体", "いや": None, "あのう": None}.items():
            self.assertEqual(ending(said), name, said)
        self.assertEqual([polite(s) for s in ("参ります", "そうですの", "行くよ", "食べた", "ありがとう", "うん", "時計屋だ")], [True, True, False, False, None, None, False])
        t = traits(rows(1)[::2])
        self.assertEqual((t["lines"], t["first"]["俺"], t["polite"]), (13, 3, 0))

    def test_guess_finds_the_speaker(self):
        g = Guess({"haru": rows(1)[::2], "towa": rows(1)[1::2]})
        self.assertEqual([max(s, key=s.get) for s in (g.scores([dict(text="俺は知らないぜ。好きにしな。")]), g.scores([dict(text="わたくしは承知しております。")]))], ["haru", "towa"])


class Matching(unittest.TestCase):
    def setUp(self):
        self.book = Book(rows())
        self.match = Match(self.book)

    def rules(self, who, text):
        return {r for r, *_ in self.match.line(who, text, cast=["haru", "towa"])}

    def test_real_lines_are_left_alone(self):
        for r in rows(1):
            self.assertEqual(self.rules(r["characterId"], r["text"]), set(), r["text"])

    def test_each_kind_of_break(self):
        self.assertEqual(self.rules("haru", "僕は時計屋だ。"), {"voice_self"})
        self.assertEqual(self.rules("haru", "そいつは直らないのじゃ。"), {"voice_ending"})
        self.assertEqual(self.rules("haru", "時計屋です。"), {"voice_polite"})
        self.assertEqual(self.rules("towa", "記録を確かめに来た。"), {"voice_polite"})
        self.assertEqual(self.rules("towa", "ハルくん、嘘はいけません。"), {"voice_call"})
        self.assertEqual(self.rules("haru", "知らないね。ご冗談を。"), {"voice_habit"})

    def test_copy_and_whole(self):
        size, row = self.match.copied("haru", "まあ聞け。あの時計は、親父が最後に直した一台なんだよ。")
        self.assertEqual((size, row["text"][:5]), (16, "あの時計は"))
        self.assertIsNone(self.match.copied("haru", "看板はもう無い。"))
        self.assertEqual(self.match.whole("haru", [t for t in TOWA if "ハル" not in t][:8], ["haru", "towa"]), "towa")
        self.assertIsNone(self.match.whole("haru", HARU[:8], ["haru", "towa"]))
        self.assertIsNone(self.match.whole("haru", TOWA[:3], ["haru", "towa"]))

    def test_few_lines_say_nothing(self):
        small = Match(Book(rows(1)[:6]))
        self.assertEqual(small.line("haru", "僕は時計屋ですわ。", cast=["haru", "towa"]), [])


class Packing(unittest.TestCase):
    def test_pick_is_varied_and_near_the_scene(self):
        book = Book(rows())
        got = pick(book, "haru", ["haru", "towa"], "時計の修理を断る", count=5)
        self.assertEqual(len({r["text"] for r, _, _ in got}), 5)
        self.assertTrue(any("時計" in r["text"] for r, _, _ in got))
        self.assertGreater(len({act for _, act, _ in got}), 1)
        self.assertLessEqual(sum(len(r["text"]) for r, _, _ in pick(book, "haru", room=40)), 40)

    def test_pack_shows_counts_and_sources(self):
        book = Book(rows())
        text = bundle(book, ["haru", "towa"], "時計店で断る", count=4)
        for word in ("一人称：俺（12回）", "ハル（haru）　52行から。実際の台詞", "トワの呼び方：「トワ」8回", "— 灯の町／", " → "):
            self.assertIn(word, text)
        self.assertEqual(card(book, "だれか"), None)
        self.assertIn("推測を含む", card(Book(rows(1)), "haru")["basis"])
        with self.assertRaises(ZenithError):
            bundle(book, [])

    def test_report_splits_by_listener_and_time(self):
        given = [dict(r, to="towa" if i % 4 else "mei", at="一章" if i < 52 else "二章") for i, r in enumerate(rows())]
        r = report(Book(given), "haru")
        self.assertEqual([x["時点"] for x in r["時期別"]], ["一章", "二章"])
        self.assertEqual({x["相手"] for x in r["相手別"]}, {"トワ", "mei"})

    def test_names_are_looked_up(self):
        book = Book(rows())
        self.assertEqual((book.find("ハル"), book.find("towa")), ("haru", "towa"))
        with self.assertRaisesRegex(ZenithError, "台詞の多い人は ハル（haru）"):
            book.find("だれ")


class Gathering(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)

    def put(self, name, raw, encoding="utf-8"):
        path = self.dir / name
        path.write_bytes(raw.encode(encoding))
        return path

    def test_every_form(self):
        names = {"haru": ["ハル"], "towa": ["トワ"]}
        cases = {
            "a.txt": "【ハル】\n「断るよ」\n\n【トワ】\n「では、せめて」\n\n雨の音。\n【ハル】\n「好きにしな」\n",
            "b.txt": "ハル（苦笑）「几帳面だね」\nトワ：「仕事ですので」\n（トワ）「失礼します」\n地の文。\n",
            "c.srt": "1\n00:00:01,000 --> 00:00:03,000\nハル：雨だねえ\n\n2\n00:00:03,500 --> 00:00:05,000\n（トワ）\n傘をお持ちします\n\n3\n00:00:06,000 --> 00:00:07,000\nだれの声だ\n",
            "e.ass": "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\nDialogue: 0,0:00:01.00,0:00:02.00,Default,ハル,0,0,0,,{\\i1}待ちな\\Nトワ、早く\n",
            "f.txt": "　ハルは看板を外した。\n「断るよ」とハルが言った。\n　雨が強くなった。\n「傘、忘れてるよ」\n　ハルが声をかけた。\n　雨は止まない。\n",
            "g.zs": "# 題\n== shop ｜ 榊時計店\nハル「断るよ。」 [声:追い返す気はない] #k3f9wq\n棚の時計が鳴る。 #k3f9wr\nトワ「では、また」 #k3f9ws\n",
            "h.jsonl": '{"speaker":"ハル","line":"おう"}\n壊れた行\n',
            "i.json": '{"lines":[{"名前":"トワ","セリフ":"はい"}]}',
        }
        want = {"a.txt": ("書き起こし", 3, 0, 0), "b.txt": ("書き起こし", 3, 0, 0), "c.srt": ("字幕", 2, 1, 0), "e.ass": ("字幕", 1, 0, 0), "f.txt": ("小説", 2, 0, 0),
                "g.zs": ("台本", 2, 0, 0), "h.jsonl": ("台詞集", 1, 0, 1), "i.json": ("台詞集", 1, 0, 0)}
        for name, raw in cases.items():
            got, unknown, (r,) = gather([self.put(name, raw)], names)
            self.assertEqual((r["kind"], r["lines"], r["unknown"], r["skipped"]), want[name], name)
            self.assertTrue(all(x["characterId"] in names for x in got), name)
            self.assertTrue(Lines.read(self.put("out.jsonl", "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in got))).rows, name)

    def test_every_script_kind(self):
        """`zenith script read` で読める形なら、台詞も拾える。"""
        want = {"road.yarn": 6, "gate.ink": 5, "cellar.twee": 2, "shop.rpy": 8, "station.ks": 6}
        self.assertEqual({Path(x).suffix for x in want} | {".tw"}, set(KINDS))
        for name, count in want.items():
            got, _, (r,) = gather([ROOT / "tests/data/formats" / name])
            self.assertEqual((r["kind"], len(got)), ("台本", count), name)
        got, unknown, _ = gather([self.put("m.zs", "== a\n？？？「誰だ」\n？？？「俺だ」 [正体:ハル]\n=> END\n")])
        self.assertEqual(([r["character"] for r in got], [r["text"] for r in unknown]), (["ハル"], ["誰だ"]))

    def test_shift_jis_table_and_round_trip_of_unknown(self):
        path = self.put("d.csv", "話者,台詞,場面,相手\nハル,時計は止まってない,店先,トワ\n,わたくしが確かめに参ります,店先,\n", "cp932")
        got, unknown, _ = gather([path], {"haru": ["ハル"], "towa": ["トワ"]})
        self.assertEqual((got[0]["to"], got[0]["source"], len(unknown)), ("towa", "d.csv:1", 1))
        self.assertEqual(suggest(unknown, Book(rows()))[0]["hint"], "towa")
        filled = self.put("again.tsv", ask(unknown).replace("\n\ttowa", "\nトワ\ttowa"))
        again, left, _ = gather([filled], {"towa": ["トワ"]})
        self.assertEqual((again[0]["characterId"], again[0]["source"], left), ("towa", "d.csv:2", []))

    def test_command_line(self):
        def run(*args):
            return subprocess.run([sys.executable, str(ZENITH), "voice", *map(str, args)], cwd=self.dir, capture_output=True, text=True, encoding="utf-8")
        self.put("in.txt", "ハル「断るよ」\nトワ「では、また」\nハル「好きにしな」\n")
        self.assertIn("台詞：3", run("gather", "in.txt", "--out", "x.jsonl").stdout)
        self.assertIn("もうある", run("gather", "in.txt", "--out", "x.jsonl").stderr)
        self.assertIn("## ハル（ハル）", run("pack", "--who", "ハル", "--file", "x.jsonl").stdout)
        self.assertIn("見た台詞：3", run("match", "in.txt", "--file", "x.jsonl").stdout)
        self.assertIn("台詞集が無い", run("profile", "--who", "ハル").stderr)


class InsideAWork(Base):
    """作品の中では、台詞集を置くだけで、執筆票と検査の両方に効く。"""
    def setUp(self):
        super().setUp()
        self.card(cast=["a", "b"], goal="時計の修理を断る", length=[1, 400])
        self.fill()

    def fill(self, work="前の作品", **config):
        said = [dict(r, characterId="a" if r["characterId"] == "haru" else "b", character="朝倉" if r["characterId"] == "haru" else "番場", work=work,
                     text=r["text"].replace("トワ", "番場").replace("ハル", "朝倉")) for r in rows()]
        (self.root / "lines").mkdir(exist_ok=True)
        (self.root / "lines/old.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in said), encoding="utf-8")
        if config:
            save(self.root / "zenith.json", dict(load(self.root / "zenith.json"), **config))
        self.work = Work(self.root)

    def flags(self, body):
        return {f["rule"]: f for f in inspect(self.work, self.work.card("s"), body)["findings"] if f["rule"].startswith("voice_")}

    def test_ticket_carries_the_voice(self):
        ticket = writer(self.work, self.work.card("s"))
        for word in ("一人称：俺（12回）", "実際の台詞", "親父が最後に直した"):
            self.assertIn(word, ticket)

    def dated(self, *pairs, **config):
        """[(時点, 台詞)] を、朝倉の台詞集にする。間に番場の返事を挟む。"""
        out = []
        for n, (at, said) in enumerate(pairs):
            for who, name, text in (("b", "番場", f"番場の{n}つめの返事です。"), ("a", "朝倉", said)):
                out.append(dict(characterId=who, character=name, work="灯の町", scene="店", source=str(len(out)), text=text, **({"at": at} if at else {})))
        (self.root / "lines").mkdir(exist_ok=True)
        (self.root / "lines/old.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")
        save(self.root / "zenith.json", dict(load(self.root / "zenith.json"), **config))
        self.work = Work(self.root)

    def test_nothing_after_the_clock_reaches_the_writer(self):
        self.dated(("第1話", "俺は時計屋だ。医者じゃない。"), ("第9話", "俺が師匠を殺したんだ。"), ("第3話", "そいつは直らないぜ。"), ("", "いつの日か思い出すさ。"), clocks={"灯の町": "第3話"})
        ticket, made = writer(self.work, self.work.card("s")), bundle(of(self.work), ["a", "b"])
        for shown in (ticket, made):
            self.assertIn("時計屋だ", shown)
            self.assertIn("直らないぜ", shown)
            for hidden in ("師匠を殺した", "いつの日か", "1つめの返事", "3つめの返事"):
                self.assertNotIn(hidden, shown)
        self.assertIn("見本に出していない台詞：1行", made)
        book = of(self.work)
        self.assertEqual((len(book.rows("a")), book.before(book.rows("a")[1])["text"]), (3, "番場の2つめの返事です。"))
        run = lambda *args: cli("--work", str(self.root), *args)  # noqa: E731
        code, out, _ = run("lines", "た", "--limit", "50", "--json")
        got = json.loads(out)
        self.assertEqual((code, [r["text"] for r in got["found"]]), (0, []))
        self.assertEqual(got["時点"], ["『灯の町』は 第3話 まで。先の話の2行は外し、前後を決められない2行は数えるだけにした"])
        file = str(self.root / "lines/old.jsonl")
        for args in (("voice", "pack", "--who", "朝倉", "--file", file), ("lines", "殺", "--file", file), ("voice", "profile", "--who", "朝倉")):
            code, out, err = run(*args)
            self.assertEqual((code, "殺した" in out), (0, False), err)
        self.dated(("第1話", "俺は時計屋だ。医者じゃない。"), ("第9話", "俺が師匠を殺したんだ。"), clocks={})
        self.assertIn("師匠を殺した", bundle(of(self.work), ["a"]))

    def test_lines_around_a_removed_one_are_not_a_conversation(self):
        out = [dict(characterId=w, character=w, work="灯の町", scene="店", source=str(n), text=f"{n}つめの長い台詞です。", at=at) for n, (w, at) in enumerate((("甲", "第1話"), ("甲", "第9話"), ("乙", "第1話")))]
        book = make(Lines(out).until({"灯の町": "第3話"}))
        self.assertIsNone(book.before(book.rows("乙")[0]))

    def test_the_limit_is_never_dropped_in_silence(self):
        self.dated(("第9話", "俺が師匠を殺したんだ。"), clocks={"灯の町": "第3話"})
        code, _, err = cli("--work", str(self.root), "voice", "pack", "--who", "朝倉")
        self.assertEqual((code, "先の話の2行は外し" in err), (2, True), err)
        self.dated(("第9話", "俺が師匠を殺したんだ。"), clocks={"灯の街": "第3話"})
        self.assertIn("この作品名が無い", "".join(of(self.work).notes))
        save(self.root / "zenith.json", dict(load(self.root / "zenith.json"), clocks={"灯の町": "3.05"}))
        code, out, err = cli("--work", str(self.root), "voice", "pack", "--who", "朝倉", "--file", str(self.root / "lines/old.jsonl"))
        self.assertEqual((code, out, "区別できない" in err), (2, "", True), err)

    def test_gather_can_date_the_lines(self):
        self.dated(("第1話", "俺は時計屋だ。医者じゃない。"), clocks={"灯の町": "第3話"})
        path = self.root.parent / "三話.txt"
        path.write_text("朝倉「看板はもう下ろした」\n番場「では、また参ります」\n「誰の声だろうか」\n朝倉「好きにしなよ」\n", encoding="utf-8")
        run = lambda *args: cli("--work", str(self.root), "voice", "gather", str(path), "--title", "灯の町", *args)  # noqa: E731
        code, out, _ = run("--out", str(self.root.parent / "x.jsonl"))
        self.assertIn("時点なし", out)
        code, out, err = run("--at", "第3話")
        self.assertEqual((code, "時点なし" in out), (0, False), err)
        self.assertIn("看板はもう下ろした", bundle(of(Work(self.root)), ["a"]))
        self.assertIn("第3話", (self.root / "lines/灯の町.話者不明.tsv").read_text(encoding="utf-8"))
        self.assertEqual(run("--at", "3.05", "--out", str(self.root.parent / "y.jsonl"))[0], 2)

    def test_check_uses_the_corpus(self):
        found = self.flags("朝倉は鍵を渡した。\n「僕は時計屋ですわ」と朝倉が言った。\n扉が閉まる。")
        self.assertEqual(set(found), {"voice_self", "voice_ending", "voice_polite"})
        self.assertEqual({f["severity"] for f in found.values()}, {"warn"})
        self.assertEqual(self.flags("朝倉は鍵を渡した。\n「俺は時計屋だ」と朝倉が言った。\n扉が閉まる。"), {})
        copy = "朝倉は鍵を渡した。\n「あの時計は、親父が最後に直した一台だ」と朝倉が言った。"
        self.assertIn("前の作品", self.flags(copy)["voice_copy"]["detail"])
        self.fill(work=self.work.config["title"])
        self.assertEqual(self.flags(copy), {}, "自分の作品の台詞は、丸写しと言わない")

    def test_canon_wins_over_the_corpus(self):
        doc = load(self.root / "canon/a.json")
        doc["people"]["a"]["self"] = ["僕"]
        save(self.root / "canon/a.json", doc)
        self.work = Work(self.root)
        self.assertEqual(self.flags("「僕は時計屋だ」と朝倉が言った。"), {})

    def test_commercial_work_hides_unlicensed_samples(self):
        self.fill(commercial=True)
        ticket = writer(self.work, self.work.card("s"))
        self.assertIn("一人称：俺（12回）", ticket)
        self.assertNotIn("親父が最後に直した", ticket)
        self.assertIn("見本を出していない作品：前の作品", bundle(of(self.work), ["a"]))
        add(self.work, dict(kind="material", name="前の作品", license="自作", by="human"))
        self.work = Work(self.root)
        self.assertIn("親父が最後に直した", writer(self.work, self.work.card("s")))

    def test_gather_from_the_manuscript(self):
        put(self.work, "s", "朝倉は鍵を渡した。\n「俺は時計屋だ」と朝倉が言った。\n扉が閉まる。")
        accept(self.work, "s", force="試し")
        got = accepted(Work(self.root))
        self.assertEqual([(r["characterId"], r["to"], r["text"]) for r in got], [("a", "b", "俺は時計屋だ")])


if __name__ == "__main__":
    unittest.main()
