import json
import re
import time
import unittest

from tests.test_store import ROOT, Base, cli
from zenith_engine.lang import Page, hira, numbers, polarity
from zenith_engine.lang.lexicon import Lexicon
from zenith_engine.lang.speakers import attribute, selves
from zenith_engine.lang.trace import Flat, traces
from zenith_engine.recall.index import Index, of_work
from zenith_engine.recall.lines import Lines
from zenith_engine.store import Work

BENCH = ROOT / "evals/bench"
LINES = ROOT / "tests/data/lines.jsonl"


class Reading(unittest.TestCase):
    def test_page_cuts_quotes_and_sentences(self):
        page = Page("　雨だ。\n「来たか。『帰る』と言ったのに」と灯が笑う。（まずい）\n\n「閉じ忘れ\n　次の段落。")
        self.assertEqual([(p.kind, p.text) for p in page.pieces][:5],
                         [("tell", "雨だ。"), ("say", "来たか。『帰る』と言ったのに"), ("tell", "と灯が笑う。"), ("think", "まずい"), ("say", "閉じ忘れ")])
        self.assertEqual(len(page.unclosed), 1)
        self.assertEqual([s.line for s in page.sentences][:3], [1, 2, 2])
        for p in page.pieces:
            self.assertEqual(page.body[p.start:p.end].strip(), p.text)

    def test_polarity(self):
        rows = """打たなかった。|打|denied
鍵は渡さずに、扉を閉めた。|鍵|denied
手紙を読もうとして、やめた。|手紙を読|tried
引かないわけにはいかなかった。|引|done
発煙筒は、焚かなかった。|発煙筒|denied
鍵を渡し、何も言わなかった。|鍵を渡|done
旗を揚げるしかなかった。|旗を揚げ|done
縄は使わん。|縄|denied
頁を開いたまま動かない。|頁を開い|done
鍵を渡さねばならなかった。|鍵を渡|done
旗を揚げに行くのはやめた。|旗を揚げ|denied
数を数えるのをやめなかった。|数を数え|done
鍵を渡しそびれた。|鍵を渡|tried
手紙は読まれぬまま、箱に残った。|手紙|denied
鐘を鳴らしたら、逃げろ|鐘を鳴ら|unreal""".splitlines()
        for row in rows:
            text, mark, want = row.split("|")
            at = text.index(mark)
            self.assertEqual(polarity(text, at, at + len(mark)), want, text)

    def test_numbers_and_kana(self):
        self.assertEqual([n[:2] for n in numbers("一時間半歩き、九百十二度。３本と二〇二六年")], [(1.5, "時間"), (912, "度"), (3, "本"), (2026, "年")])
        self.assertEqual(hira("カイザン"), "かいざん")

    def test_speakers_only_when_sure(self):
        work = Work(BENCH / "work")
        wrong = []
        truth = {"c03s1": "akari kuze akari kuze kuze akari kuze akari", "c03s2": "hasumi akari hasumi akari hasumi akari hasumi hasumi hasumi",
                 "c04s1": "kuze kuze akari kuze akari kuze hasumi akari"}
        sure = 0
        for key, want in truth.items():
            page = Page((BENCH / f"drafts/{key}.txt").read_text(encoding="utf-8"))
            for v, who in zip(attribute(page, work, work.card(key)["cast"]), want.split(), strict=True):
                sure += v.sure
                if v.sure and v.who != who:
                    wrong.append((key, v.piece.text))
        self.assertEqual(wrong, [])
        self.assertGreaterEqual(sure, 11)

    def test_selves_are_whole_words(self):
        """別の語の一部を一人称と数えず、後ろに何が来ても見落とさない。"""
        for said in ("いわしを焼く", "まわしを締める", "この本をわたしに来た", "橋わたしをする", "引きわたしだ", "見ておれ。", "黙っておれ！", "だれのおかげだ", "公私の別", "私立の学校", "俺様だ", "無私の人", "あらわしが飛ぶ",
                     "鍵をわたし、帰った", "花見わしや"):
            self.assertEqual(selves(said), [], said)
        for said, want in {"私から話す": "私", "俺ら三人で行く": "俺", "俺なんかに": "俺", "わしゃ知らん": "わし", "わしらのう": "わし", "おれしかいない": "俺", "あたしだけ": "あたし", "ぼくねえ": None, "ぼくね、": "僕",
                           "昔わしが見た": "わし", "それはおれのだ": "俺", "と言ったおれが": "俺", "わたしたちは": "私", "私自身": "私", "オレさ": "俺", "ボクより": "僕", "私、帰る": "私", "だれよりわたしが": "私", "拙者ども": "拙者"}.items():
            self.assertEqual([w for w, _ in selves(said)], [want] if want else [], said)

    def test_selves_skip_nested_quotes(self):
        self.assertEqual([w for w, _ in selves("俺は聞いた。『私が直す』とな。私立の学校だ")], ["俺"])


class OneLetterSecret(unittest.TestCase):
    """伏せる語が漢字1字でも、本文と読みから見つけ、落ちない。"""

    def test_one_kanji(self):
        secret = {"words": ["病"], "read": ["やまい"]}
        self.assertEqual(traces(Flat("その王は笑った。"), secret), [])
        self.assertEqual([r[0] for r in traces(Flat("王は病だ。やまいだ。"), secret)], ["secret_word", "secret_reading"])


class Recall(unittest.TestCase):
    def test_bench_target(self):
        index, hit = of_work(Work(BENCH / "work")), {"dev": 0, "holdout": 0}
        for q in json.loads((BENCH / "recall.json").read_text(encoding="utf-8"))["questions"]:
            hit[q["split"]] += q["want"] in [k for k, _ in index.search(q["q"], 10)]
        self.assertGreaterEqual(min(hit.values()), 17, hit)

    def test_words_of_the_work_extend_the_dictionary(self):
        docs = {"a": "霧笛は三度鳴る。", "b": "海が光る。"}
        self.assertEqual(Index(docs).search("フォグホーン"), [])
        lex = Lexicon([{"w": "霧笛", "read": "むてき", "same": ["フォグホーン"]}])
        self.assertEqual([k for k, _ in Index(docs, lex).search("フォグホーン")], ["a"])
        self.assertEqual([k for k, _ in Index(docs, lex).search("ムテキの回数")], ["a"])

    def test_speed(self):
        docs = {f"f{i}": f"第{i}の塔には、{i % 97}番の鐘と青い旗がある。" for i in range(5000)}
        start = time.process_time()
        index = Index(docs)
        index.search("青い旗のある塔")
        self.assertLess(time.process_time() - start, 3)


class Dialogue(Base):
    def test_search_rules_kept_from_the_java_service(self):
        lines = Lines([dict(characterId=f"c{i % 3}", character=f"話者{i % 3}", work="甲", scene=f"第{i % 5}場", source="t", text="灯" * (i % 10 + 1)) for i in range(2000)])
        found = lines.search("灯", limit=200)
        self.assertEqual([r["score"] for r in found], [30] * 200)
        self.assertEqual(len(lines.search("灯", limit=999)), 200)
        self.assertEqual(len(lines.search("灯", limit=0)), 1)
        self.assertEqual(lines.search(), [])
        self.assertTrue(all(r["characterId"] == "c1" and "第3場" in r["scene"] for r in lines.search("灯", "話者1", "甲", "第3場")))
        self.assertEqual(lines.search("話者2", limit=1)[0]["score"], 2)

    def test_voice(self):
        voice = Lines.read(LINES).voice("ミナト")
        self.assertIn("俺", voice["first"])
        self.assertTrue(all(re.search(r"[^。！？…]$", e) for e, _ in voice["endings"]))
        code, out, _ = cli("lines", "--file", str(LINES), "--people", "--json")
        self.assertEqual(code, 0)
        self.assertGreaterEqual(len(json.loads(out)["people"]), 2)

    def test_recall_command_hides_what_the_person_does_not_know(self):
        code, out, _ = cli("recall", "犯人", "--json", "--work", str(self.root))
        self.assertEqual([r["id"] for r in json.loads(out)["found"]], ["killer"])
        code, out, _ = cli("recall", "犯人", "--who", "a", "--json", "--work", str(self.root))
        self.assertEqual(json.loads(out)["found"], [])


if __name__ == "__main__":
    unittest.main()
