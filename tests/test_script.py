import csv
import functools
import io
import json
from pathlib import Path
import random
import re
import shutil
import tempfile
import unittest
from unittest import mock
from xml.etree import ElementTree

from tests.test_store import cli
from zenith_engine.base import ZenithError, load, save
from zenith_engine.direct import desk, flow
from zenith_engine.script import from_v1, lang, out, parse, stamp, write
from zenith_engine.script.check import check, inspect
from zenith_engine.script.flow import Tour, transcripts
from zenith_engine.script.read import read
from zenith_engine.script.zs import bare, everything, speaking
from zenith_engine.store import Work, create
from zenith_engine.store.commit import accept, put

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "tests/data"
SHOP = """# 時計店
~ proof = false
~ trust = 0

== shop ｜ 榊時計店 ｜ 前夜
（看板の灯だけが消えている。）
ハル「断るよ」 [声:低く]
棚の時計が鳴る。
? 証拠を見せる +proof
    津久井「調べました」
    ~ trust += 2
? 黙って待つ
    ハル「……帰りな」
{proof, trust >= 2} ハル「四分だね」
{else} ハル「何の用か、言ってからにしな」
-> door

== door ｜ 店の外
? 引き返す {!proof} -> shop
? 駅へ行く -> END 朝
"""


def rules(found):
    return {f["rule"] for f in found}


def said(script):
    return {r["id"]: r["text"] for _, r in everything(script) if speaking(r)}


def rand(seed):
    """乱数の台本。条件、入れ子の選択肢、数、記号の混じった文を含む。"""
    r = random.Random(seed)
    ids = [f"n{i}" for i in range(r.randint(2, 5))]
    odd = ["ふつうの文。", "A: 半角のコロン", "{かっこ} と | 縦棒", "#印 と [角]", "// 二本線 -> 矢印", "* 星", "- 引く", "= 等しい", "50% & <b>太字</b>", "C:\\道", "(丸) 括弧"]
    cond = lambda: r.choice([["var", "a"], ["not", ["var", "b"]], ["cmp", "x", ">=", 1], ["and", ["var", "a"], ["cmp", "x", "<", 2]], ["or", ["var", "b"], ["cmp", "x", "==", 0]]])  # noqa: E731

    def one():
        return r.choice([lambda: dict(k="say", who=r.choice(["ハル", "津久井"]), text=r.choice(odd)), lambda: dict(k="tell", text=r.choice(odd)), lambda: dict(k="stage", text="灯が消える"),
                         lambda: dict(k="set", name=r.choice("ab"), op="=", value=r.random() < .6), lambda: dict(k="set", name="x", op=r.choice(["+=", "-=", "="]), value=r.randint(0, 2))])()

    def rows(depth, i):
        leave = lambda: dict(k="jump", to=r.choice(ids[i + 1:])) if i + 1 < len(ids) else dict(k="end", name="おわり")  # noqa: E731
        got = [one() for _ in range(r.randint(1, 3))]
        if r.random() < .5:
            got.append(dict(k="when", arms=[{"if": cond(), "rows": [one()]}, {"rows": [one()]}]))
        if depth < 2 and r.random() < .7:
            got.append(dict(k="pick", options=[dict(k="option", text=f"{r.choice(odd)}{n}", rows=rows(depth + 1, i) if r.random() < .5 else [one(), leave()], **({"if": cond()} if n and r.random() < .4 else {}))
                                               for n in range(r.randint(2, 3))]))
        return got + ([leave()] if depth == 0 or r.random() < .4 else [])
    return dict(title="乱数", start="n0", vars=dict(a=False, b=True, x=0), nodes=[dict(id=k, rows=rows(0, i)) for i, k in enumerate(ids)])


class Notation(unittest.TestCase):
    def test_write_and_parse_agree(self):
        for seed in range(80):
            body = write(rand(seed))
            self.assertEqual(write(parse(body)), body, seed)

    def test_ids_stay_when_lines_move(self):
        body, added = stamp(SHOP)
        self.assertEqual(added, len(said(parse(body))))
        self.assertEqual(stamp(body), (body, 0))
        before = said(parse(body))
        lines = body.splitlines()
        at = next(i for i, x in enumerate(lines) if "棚の時計" in x)
        after = said(parse(stamp("\n".join([*lines[:at], "ハル「灯は消したはずだ」", *lines[at:]]))[0]))
        self.assertEqual(len(after), len(before) + 1)
        self.assertEqual({k: after.get(k) for k in before}, before)

    def test_choices_that_look_like_orders(self):
        for text in ("1+x を選ぶ", "A+B", "右 -> 左", "a -> b", "{k}", "鍵 => 扉", "番号 #abc", "→ 進む"):
            script = dict(title="", vars={}, nodes=[dict(id="a", rows=[dict(k="tell", text=text), dict(k="pick", options=[dict(k="option", text=text, rows=[dict(k="end", name="x")])])])])
            again = parse(write(script))
            self.assertEqual([r["text"] for _, r in everything(again) if speaking(r)], [text, text])
        for mark in ("=> END 朝", "=> 朝", "-> END 朝"):
            self.assertEqual([r["name"] for _, r in everything(parse(f"== a\n? 行く {mark}\n? 待つ\n{mark}\n")) if r["k"] == "end"], ["朝", "朝"])

    def test_brackets_and_hidden_names(self):
        body = "== a\n（看板（大）が消える）\n（甲）と（乙）が並ぶ。\n？？？「誰だ」 [正体:ハル]\n? 行く\n{x} ？？？（低く）「行くな」\n=> END x\n"
        script = parse(body)
        self.assertEqual([r["k"] for r in script["nodes"][0]["rows"]], ["stage", "tell", "say", "pick", "when", "end"])
        self.assertEqual(bare(parse(write(script))), bare(script))
        odd = dict(title="", vars={}, nodes=[dict(id="a", rows=[dict(k="stage", text="show at Position(x=1"), dict(k="stage", text="at(x) と (y)"), dict(k="end", name="x")])])
        self.assertEqual(bare(parse(write(odd))), odd)
        self.assertIn("誰だ", out.recording(script, "ハル"))

    def test_broken_lines_name_the_place(self):
        for bad, word in (("== a\n? 進む -> 出口\n=> END x\n", "2"), ("== a\n{x >} ハル「あ」\n=> END x\n", "2"), ("ハル「節が無い」\n", "1")):
            with self.assertRaises(ZenithError) as got:
                parse(bad, "台本")
            self.assertIn(word, str(got.exception))

    def test_old_json_keeps_ids_and_paths(self):
        old = load(DATA / "v1-four-minutes/script.json")
        script = parse(stamp(write(from_v1(old, {"haru": "ハル", "tsukui": "津久井"}, "c01s1")))[0])
        everyone = [x for n in old["nodes"] for x in n["lines"] + [y for c in n.get("choices", []) for y in [c, *c.get("reply", [])]] if "text" in x]
        self.assertEqual(sorted(said(script).values()), sorted(x["text"] for x in everyone))
        self.assertEqual({r["who"] for _, r in everything(script) if r["k"] == "say"}, {"ハル", "津久井"})


class Paths(unittest.TestCase):
    def found(self, body):
        return check([(None, parse(body))])[0]

    def test_giving_up_is_said(self):
        with mock.patch("zenith_engine.script.check.Tour", functools.partial(Tour, cap=3)):
            self.assertIn("too_many_paths", rules(self.found(SHOP)))
        self.assertNotIn("too_many_paths", rules(self.found(SHOP)))

    def test_holes(self):
        cases = {
            "unknown_target": "== a\nあ。\n-> none\n", "open_end": "== a\nあ。\n", "unreachable": "== a\nあ。\n=> END x\n\n== b\nい。\n=> END y\n",
            "no_ending": "== a\nあ。\n-> b\n\n== b\nい。\n-> a\n", "stuck": "~ k = false\n\n== a\n? 進む {k} -> b\n? 戻る {k} -> b\n\n== b\n~ k = true\n=> END x\n",
            "never_offered": "~ k = false\n\n== a\n? 進む -> b\n? 抜ける {k} -> b\n\n== b\n~ k = true\n=> END x\n",
            "flag_never_set": "== a\n? 進む -> b\n? 抜ける {ghost} -> b\n\n== b\n=> END x\n",
            "path_missing": "== a\n? 鍵を取る +key -> b\n? 置いていく -> b\n\n== b\n~ assume {key}\n=> END x\n",
            "unused_flag": "== a\n~ seen = true\nあ。\n=> END x\n",
            "flat_choice": "== a\n? はい -> b\n? ええ -> b\n\n== b\nあ。\n=> END x\n",
            "masked_speaker": None, "never_shown": "~ k = false\n\n== a\n? 進む -> b\n? 抜ける -> c\n\n== b\n{k} あ。\n=> END x\n\n== c\n~ k = true\n=> END y\n",
            "type_clash": "~ k = 0\n\n== a\n? 進む +k -> b\n? 戻る {k >= 2} -> b\n\n== b\n=> END x\n",
            "duplicate_choice": "== a\n? はい -> b\n? はい -> c\n\n== b\nあ。\n=> END x\n\n== c\nい。\n=> END y\n",
            "monologue": "== a\n" + "ハル「あ」\n" * 5 + "=> END x\n",
            "box_length": "== a\nハル「" + "長" * 90 + "」\n=> END x\n"}
        del cases["masked_speaker"]
        for rule, body in cases.items():
            self.assertIn(rule, rules(self.found(body)), rule)
        self.assertLessEqual(rules(self.found(SHOP)), {"flat_choice"})
        self.assertEqual([f for f in self.found(SHOP) if f["severity"] == "error"], [])

    def test_the_path_is_shown(self):
        found = self.found("== a\n? 鍵を取る +key -> b\n? 置いていく -> b\n\n== b\n~ assume {key}\n=> END x\n")
        self.assertIn("置いていく", next(f for f in found if f["rule"] == "path_missing")["detail"])

    def test_numbers_do_not_run_away(self):
        body = "~ n = 0\n\n== a\n~ n += 1\n? 続ける -> a\n? やめる {n >= 3} -> END x\n"
        found, tour, _ = check([(None, parse(body))])
        self.assertEqual([f for f in found if f["severity"] == "error"], [])
        self.assertEqual(set(tour.ends), {"x"})


class Formats(unittest.TestCase):
    def test_reading_back_keeps_every_path(self):
        for seed in range(60):
            script = parse(stamp(write(rand(seed)))[0])
            for kind, make in ((".yarn", out.yarn), (".ink", out.ink), (".ks", out.tyrano)):
                body, left = read(make(script), kind)
                again = parse(body)
                self.assertEqual(left, [], (seed, kind))
                self.assertEqual(said(again), said(script), (seed, kind))
                self.assertEqual(transcripts(again, 200, 6), transcripts(script, 200, 6), (seed, kind))

    def test_hand_written_files_play_as_in_the_real_engines(self):
        """答えの real.json は、本物の ink（inkjs 2.4.1）、Yarn Spinner 3.3.2、TyranoScript 6.00 で、全部の道をたどった記録。"""
        real = load(DATA / "formats/real.json")
        flat = lambda x: re.sub(r"[\s_\u0001:「」【】｜]|《[^》]*》", "", "".join(x))  # noqa: E731
        for name, want in real.items():
            body, left = read((DATA / "formats" / name).read_text(encoding="utf-8"), Path(name).suffix, Path(name).stem)
            self.assertEqual([x for x in left if "文字の飾り" not in x], [], name)
            mine = {",".join(map(str, k)): ["".join(flat(w + t) for w, t in shown), [flat(w) for w in ways]] for k, (shown, ways) in transcripts(parse(body), 400, 8).items()}
            self.assertEqual(mine, {k: ["".join(map(flat, shown)), [flat(w) for w in ways]] for k, (shown, ways) in want.items()}, name)

    def test_twee_and_renpy(self):
        body, left = read((DATA / "formats/cellar.twee").read_text(encoding="utf-8"), ".twee")
        script = parse(body)
        self.assertEqual((left, script["title"], script["vars"]), ([], "地下の扉", {"lamp": False, "steps": 0}))
        self.assertIn("? 床の扉を開ける {lamp | steps > 2} -> n3", body)
        body, left = read((DATA / "formats/shop.rpy").read_text(encoding="utf-8"), ".rpy")
        self.assertIn("#start_01", body)
        self.assertIn("津久井「三日調べました。」", body)
        self.assertEqual(sorted(int(x.split("行")[0]) for x in left), [6, 12, 29, 41])
        self.assertEqual(body.count("未変換"), 3)

    def test_tyranoscript(self):
        """手書きの癖：日本語のラベル、マクロ、[if] の中の選択肢、改ページまでが1つの台詞、名を伏せた話者。"""
        body, _ = read((DATA / "formats/station.ks").read_text(encoding="utf-8"), ".ks", "station")
        for line in ("// 印 v1 ＝ f.切符", "駅員「お客さん、終点ですよ」 [表情:smile]", "旅人「[乗り過ごし]、ですか\\n次は」 [表情:困り]", "ホームの灯が、｜一《ひと》つだけ残っている。", "ベンチは、冷たい。",
                     "? ベンチで待つ {!(v1, count >= 1)} -> bench", "駅員「切符が、まだですよ」", "=> END title.ks へ"):
            self.assertIn(line, body)
        self.assertIn("？？？「誰だ」", read("*a\n#？？？\n「誰だ」[p]\n[s]\n", ".ks")[0])
        page = out.tyrano(parse(stamp("== a\n\\ハル「引用」\n\\;印\nハル「[角]と\\\\」\n=> END x\n")[0]))
        for line in (";@raw\n#\nハル「引用」[p]", "\n_;印[p]", "\n\\[角]と\\\\[p]"):
            self.assertIn(line, page)

    def test_reading_rejects_nothing_silently(self):
        body, left = read("=== a ===\n~ x = f(3)\nLIST m = p, q\nこんにちは。\n-> END\n", ".ink")
        self.assertEqual(len(left), 2)
        self.assertEqual(body.count("未変換"), 2)
        self.assertIn("こんにちは。", body)

    def test_recording_sheet(self):
        script = parse(stamp(SHOP)[0])
        rows = list(csv.DictReader(io.StringIO(out.recording(script).lstrip("\ufeff"))))
        self.assertEqual([r["話者"] for r in rows].count("ハル"), 4)
        self.assertEqual((rows[0]["声"], rows[1]["きっかけ"]), ("低く", "証拠を見せる"))
        self.assertEqual(len(list(csv.DictReader(io.StringIO(out.recording(script, "津久井").lstrip("\ufeff"))))), 1)

    def test_play_is_one_closed_page(self):
        page = out.play(parse(stamp(SHOP.replace("断るよ", "</script><img src=x onerror=alert(1)>"))[0]))
        self.assertNotIn("</script><img", page)
        self.assertNotRegex(page, r"https?://(?!www\.w3\.org)")


class Translation(unittest.TestCase):
    def test_stale_lines_are_found(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            body = stamp(SHOP)[0]
            script = parse(body)
            page = out.xliff(script, "en", {}, box=60)
            tree = ElementTree.fromstring(page.encode())
            ns = "{urn:oasis:names:tc:xliff:document:1.2}"
            for unit in tree.iter(ns + "trans-unit"):
                unit.find(ns + "target").text = "T " + unit.get("id")
            (folder / "en.xlf").write_text(ElementTree.tostring(tree, encoding="unicode"), encoding="utf-8")
            result = lang.bring(folder, folder / "en.xlf", script)
            self.assertEqual((result["taken"], result["missing"], result["stale"]), (len(said(script)), 0, []))
            # 訳している間に原文が変わった行だけが、古いと出る。
            later = parse(body.replace("断るよ", "断る"))
            changed = next(k for k, v in said(later).items() if v == "断る")
            have = lang.words(folder, "en")
            self.assertEqual(lang.state(later, have)["stale"], [changed])
            self.assertIn('state="needs-review-translation"', out.xliff(later, "en", have))
            self.assertEqual(set(said(out.swap(later, have)).values()), {"T " + k for k in said(later)})

    def test_bad_xliff(self):
        for raw in ("<x/>", "<a", '<!DOCTYPE x [<!ENTITY a "b">]><xliff version="1.2"/>', '<xliff version="2.0"/>'):
            with self.assertRaises(ZenithError):
                lang.take(raw)


class Game(unittest.TestCase):
    """作品の中の台本。カード、正本、前の場面の道と突き合わせる。"""

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.root = Path(self._dir.name) / "g"
        create(self.root, "四分", "game", length=[1, 400])
        save(self.root / "canon/a.json", {
            "people": {"h": {"name": "ハル"}, "t": {"name": "津久井"}, "s": {"name": "駅長"}},
            "facts": [{"id": "who", "text": "頼んだのは津久井の母。", "known": ["h"], "secret": {"words": ["津久井の母"]}}]})
        self.card("a", [1, 1], exits=["b"])

    def card(self, key, at, **kw):
        save(self.root / f"plan/{key}.json", {"id": key, "at": at, "pov": "t", "cast": ["t", "h"], "goal": "頼む", "stop": "店を出る",
                                              "beats": [{"id": "x", "who": "t", "do": "証拠を見せる", "mark": "証拠"}], **kw})

    def look(self, key, body):
        work = Work(self.root)
        return inspect(work, work.card(key), body)[0]

    def test_card_and_canon(self):
        good = "== a\n津久井「証拠があります」\nハル「見せな」\n-> b\n"
        self.assertEqual(self.look("a", good), [])
        self.assertIn("unknown_speaker", rules(self.look("a", good.replace("ハル「", "波留「"))))
        self.assertIn("absent_person", rules(self.look("a", good.replace("ハル「", "駅長「"))))
        self.assertIn("secret_word", rules(self.look("a", good.replace("見せな", "頼んだのは津久井の母だ"))))
        self.assertIn("direction_leak", rules(self.look("a", good.replace("津久井「", "（写真に津久井の母が写る。）\n津久井「"))))
        self.assertIn("beat_skipped", rules(self.look("a", "== a\n? 見せる -> v\n? 帰る -> b\n\n== v\n津久井「証拠があります」\n-> b\n")))

    def test_the_order_of_actions_is_judged_on_each_path(self):
        ask, bring = {"id": "x", "who": "h", "do": "重さを量る", "mark": "三十八"}, {"id": "y", "who": "t", "do": "秤を降ろす", "mark": "秤", "after": ["x"]}
        self.card("a", [1, 1], exits=["b"], beats=[ask, bring])
        look = lambda body: rules(self.look("a", "== a\n" + body + "-> b\n")) & {"beat_order", "beat_skipped"}  # noqa: E731
        self.assertEqual(look("（荷台に、鉄の秤が載っている。）\nハル「三十八キロの超過だ」\n津久井は秤を降ろした。\n"), set(), "背景に出た語を、行動と取り違えない")
        self.assertEqual(look("津久井は秤を降ろした。\nハル「三十八キロの超過だ」\n"), {"beat_order"})
        self.assertEqual(look("津久井は秤を降ろした。\nハル「三十八キロの超過だ」\n? 秤を見る\n    津久井「軽いな」\n? 荷を見る\n    津久井「重いな」\n"), {"beat_order"}, "片方の道だけで逆")
        self.assertEqual(look("ハル「行こう」\n? 量る\n    ハル「三十八キロの超過だ」\n    津久井は秤を降ろした。\n? 量らない\n    津久井「急ごう」\n"), {"beat_skipped"})

    def test_saying_that_something_did_not_happen_is_still_saying_it(self):
        beat = {"id": "x", "who": "t", "do": "去年の船のことを持ち出す", "mark": "去年"}
        self.card("a", [1, 1], exits=["b"], beats=[beat])
        self.assertEqual(rules(self.look("a", "== a\n津久井「去年の船は、戻っていません」\n-> b\n")), set())
        self.assertIn("beat_denied", rules(self.look("a", "== a\n津久井は去年のことを言わなかった。\n-> b\n")))
        self.card("a", [1, 1], exits=["b"], beats=[dict(beat, do="去年の札を渡す", mark="札")])
        self.assertIn("beat_denied", rules(self.look("a", "== a\n津久井「札は渡しません」\n-> b\n")))

    def test_a_secret_is_open_only_on_the_path_that_told_it(self):
        self.card("a", [1, 1], exits=["b"], reveal=[{"fact": "who", "to": ["t", "reader"]}])
        body = "== a\n津久井「証拠があります」\n? 問い詰める\n    ~ reveal who\n    ハル「頼んだのは、津久井の母だよ」\n? 帰る -> c\n津久井「津久井の母が……」\n-> b\n\n== c\n{}\n-> b\n"
        self.assertNotIn("secret_word", rules(self.look("a", body.format("津久井「また来ます」"))))
        found = self.look("a", body.format("津久井「津久井の母に聞きます」"))
        self.assertIn("帰る", next(f for f in found if f["rule"] in ("secret_word", "speaker_unaware"))["detail"])

    def test_reveals_follow_the_card(self):
        body = "== a\n津久井「証拠があります」\n~ reveal who\nハル「……見せな」\n-> b\n"
        self.assertIn("reveal_unplanned", rules(self.look("a", body)))
        self.assertIn("reveal_unknown", rules(self.look("a", body.replace("reveal who", "reveal ghost"))))
        self.assertIn("masked_speaker", rules(self.look("a", body.replace("ハル「", "？？？「"))))
        self.assertNotIn("masked_speaker", rules(self.look("a", body.replace("ハル「……見せな」", "？？？「……見せな」 [正体:ハル]"))))
        self.card("a", [1, 1], exits=["b"], reveal=[{"fact": "who", "to": ["t", "reader"]}])
        self.assertLessEqual({"reveal_unplanned", "reveal_skipped"} & rules(self.look("a", body)), set())
        self.assertIn("reveal_skipped", rules(self.look("a", "== a\n津久井「証拠があります」\n? 問う\n    ~ reveal who\n? 帰る -> b\n-> b\n")))

    def test_earlier_scenes_decide_what_is_carried(self):
        self.card("b", [1, 2])
        put(Work(self.root), "a", "== a\n? 証拠を見せる +proof -> b\n? 帰る -> b\n")
        body = "== b\n~ assume {proof}\n津久井「証拠は渡した」\n=> END 朝\n"
        self.assertIn("path_missing", rules(self.look("b", body)))
        self.assertNotIn("path_missing", rules(self.look("b", body.replace("~ assume {proof}\n", "{proof} ハル「見たよ」\n"))))

    def test_ticket_to_accepted(self):
        """票、返事、検査、推敲、確定までを、ゲームの形で通す。"""
        self.card("a", [1, 1], exits=["END 朝"])
        laid = desk.lay(Work(self.root), flow.step(Work(self.root)))
        ticket = Path(laid["ticket"]).read_text(encoding="utf-8")
        self.assertIn("## 記法", ticket)
        self.assertNotIn("津久井の母", ticket)
        Path(laid["answer"]).write_text("```\n== a\n津久井「証拠があります」\nハル「頼んだのは津久井の母だ」\n=> END 朝\n```\n", encoding="utf-8")
        self.assertEqual(desk.take(self.root)[0]["draft"], "a.r1.txt")
        first = (self.root / "drafts/a.r1.txt").read_text(encoding="utf-8")
        ids = said(parse(first))
        self.assertEqual(len(ids), 2)
        step = flow.step(Work(self.root))
        self.assertEqual(step["role"], "reviser")
        laid = desk.lay(Work(self.root), step)
        bad = next(n for n, x in enumerate(first.splitlines(), 1) if "津久井の母" in x)
        Path(laid["answer"]).write_text(json.dumps({"patches": [{"line": bad, "text": "ハル「名前は言わない」"}]}, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(desk.take(self.root)[0]["draft"], "a.r2.txt")
        self.assertEqual(set(said(parse((self.root / "drafts/a.r2.txt").read_text(encoding="utf-8")))), set(ids))
        self.assertTrue(accept(Work(self.root), "a", by="ai")["accepted"])
        code, text, err = cli("script", "out", "--as", "yarn", "--work", str(self.root))
        self.assertEqual(code, 0, err)
        self.assertIn("title: a", (self.root / "out/script.yarn").read_text(encoding="utf-8"))


class Commands(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._dir.cleanup)
        self.dir = Path(self._dir.name)

    def run_(self, *argv, code=0):
        got, text, err = cli("script", *map(str, argv), "--json")
        self.assertEqual(got, code, err or text)
        return json.loads(text) if text else err

    def test_files_without_a_work(self):
        file = self.dir / "shop.zs"
        file.write_text(SHOP, encoding="utf-8")
        self.assertEqual(self.run_("check", file)["errors"], [])
        self.assertIn("zenith script ids", self.run_("out", file, "--as", "yarn", code=2))
        self.assertEqual(self.run_("ids", file)["total"], self.run_("ids", file)["total"])
        for form in ("md", "csv", "yarn", "ink", "ks", "play", "json"):
            self.assertTrue(Path(self.run_("out", file, "--as", form)["file"]).stat().st_size)
        self.assertEqual(self.run_("out", file, "--as", "xliff", "--lang", "en")["missing"], 10)
        self.assertEqual(self.run_("read", self.dir / "shop.yarn", "--out", self.dir / "again.zs")["unread"], [])
        self.assertEqual(said(parse((self.dir / "again.zs").read_text(encoding="utf-8"))), said(parse(file.read_text(encoding="utf-8"))))
        self.assertIn("もうある", self.run_("read", self.dir / "shop.yarn", code=2))
        self.assertEqual(self.run_("read", self.dir / "shop.ks", "--out", self.dir / "ks.zs")["unread"], [])

    def test_same_ids_in_two_files(self):
        for name, way in (("a", "-> b"), ("b", "=> END x")):
            (self.dir / f"{name}.zs").write_text(f"== {name}\nハル「あ」 #same1\n{way}\n", encoding="utf-8")
        files = [self.dir / "a.zs", self.dir / "b.zs"]
        self.assertIn("duplicate_id", {f["rule"] for f in self.run_("check", *files, code=1)["errors"]})
        self.run_("ids", *files)
        self.assertNotIn("duplicate_id", {f["rule"] for f in self.run_("check", *files)["errors"]})
        self.assertIn("#same1", files[0].read_text(encoding="utf-8"))

    def test_the_example_is_sound(self):
        shutil.copytree(ROOT / "examples/four-minutes", self.dir / "w")
        result = self.run_("check", "--work", self.dir / "w")
        self.assertEqual((result["errors"], result["warnings"]), ([], []))
        self.assertEqual(result["metrics"]["結末"], ["二つの正しい時計", "最後の四分"])


if __name__ == "__main__":
    unittest.main()
