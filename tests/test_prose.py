"""小説の本文：顔文字を入れない、短く切り続けない。"""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/zenith-engine/scripts"))
from zenith_engine.base import section  # noqa: E402
from zenith_engine.check import claims, inspect, style  # noqa: E402
from zenith_engine.check.gap import chart  # noqa: E402
from zenith_engine.direct import tickets  # noqa: E402
from zenith_engine.lang.text import Page  # noqa: E402
from zenith_engine.store import Work  # noqa: E402

BAD = r"""(^_^) （＾＾） (^^) (^o^) (^▽^) (＾▽＾) (T_T) （ＴＴ） (TДT) (>_<) （＞＿＜） (´・ω・`) （´；ω；｀） (・∀・) ( ﾟдﾟ) (；´Д｀) (≧∇≦) (*´ω｀*) (-_-;) (ーー;) (・・;) (@_@) (｡･ω･｡)
(=^・^=) (´ー｀) (ノ∀`) m(_ _)m ＼(^o^)／ ヽ(´ー｀)ノ (？_？) (o_o) (._.) (´皿｀) ^_^ ^^; T_T >_< ;_; orz :) ;-) 😀 🤣 🥺 ☺""".split()
BAD = [x for x in BAD if x not in ("(", "ﾟдﾟ)", "m(_", "_)m")] + ["( ﾟдﾟ)", "m(_ _)m"]
GOOD = ["（笑）", "（え？）", "（……）", "（――）", "（・・・）", "（？？？）", "（1）", "（A）", "（ＡＢＣ）", "（三時）", "（はい）", "（ええっ！？）", "（株）", "（†）", "（35°）", "（ツ）", "（x^2）", "（イ）",
        "（うん、いや、でも）", "♪", "☆", "――", "……", "※", "ＴＴ", "8:30", "（※）", "（！）", "（0.5）", "（ア・イ・ウ）", "（〜）"]


def rules(text):
    return [f["rule"] for f in style.check(Page(text))]


class Kaomoji(unittest.TestCase):
    def test_faces_are_errors_everywhere(self):
        for face in BAD:
            for text in (f"　彼は{face}と書いた。\n", f"「わかった{face}」\n　ハルは頷いた。\n"):
                with self.subTest(text):
                    self.assertEqual(rules(text).count("kaomoji"), 1)
        self.assertEqual([f["severity"] for f in style.check(Page("「うん(^_^)」とハルは言った。\n")) if f["rule"] == "kaomoji"], ["error"])

    def test_other_brackets_and_marks_pass(self):
        for mark in GOOD:
            with self.subTest(mark):
                self.assertNotIn("kaomoji", rules(f"　彼は{mark}と書いた。\n「それで{mark}」\n"))


class Turns(unittest.TestCase):
    """予想どおりに進むだけの場面と、視点人物が最後に選ばない場面を知らせる。誤字脱字は、確かめる役に尋ねる。"""

    def flags(self, *beats):
        work = Work(ROOT / "evals/duel/works/tenyears")
        work.cards["c01s1"]["beats"] = [dict(id=f"b{n}", who=who, do="動く", **({"but": but} if but else {})) for n, (who, but) in enumerate(beats)]
        return {f["rule"] for f in chart(work)["findings"]}

    def test_turns(self):
        self.assertIn("smooth", self.flags(("minato", None), ("shiori", None)))
        self.assertIn("pushed", self.flags(("minato", None), ("shiori", "相手が違う")))
        self.assertFalse({"smooth", "pushed"} & self.flags(("shiori", "相手が違う"), ("minato", None)))

    def test_typo_is_asked_and_stops(self):
        work = Work(ROOT / "evals/duel/works/tenyears")
        card, body = work.card("c01s1"), "　汐里は鍋をかき混ぜて、皿おき出した。\n"
        self.assertIn("typo", [i["id"] for i in claims.sheet(work, card, body)["items"]])
        found = claims.judge(work, card, body, {"answers": [{"id": "typo", "items": [{"text": "皿を出した", "quote": "皿おき出した"}, {"text": "無い", "quote": "本文に無い引用"}]}]})["findings"]
        self.assertEqual([(f["rule"], f["severity"]) for f in found if f["rule"] == "typo"], [("typo", "error")])


class Battle(unittest.TestCase):
    """戦いの場面だけ、書く役の票に戦いの書き方が載り、短い文を責めない。"""

    def test_battle(self):
        work, body = Work(ROOT / "evals/duel/works/train"), "　跳ぶ。\n　蹴る。\n　落ちた！\n" * 12
        card = work.card("c01s1")
        seen = [(section("craft", "戦い") in tickets.writer(work, c), "choppy" in {f["rule"] for f in inspect(work, c, body)["findings"]}) for c in (card, {**card, "kind": "plain"})]
        self.assertEqual(seen, [(True, False), (False, True)])


class Rhythm(unittest.TestCase):
    """短い文と同じ文末、一言ずつの台詞が続く稿に、知らせが出る。"""

    def test_a_choppy_scene_is_flagged(self):
        found = rules("　彼は戸を開けた。\n「誰だ」\n　明かりがついた。\n「俺だ」\n" * 13)
        self.assertLessEqual({"choppy", "same_ending", "clipped_talk"}, set(found))

    def test_a_flowing_scene_is_not(self):
        tell = "　彼は戸を開けながら、昨日ここへ置いた傘がまだあるだろうかと、濡れた靴のまま奥をのぞきこんでいた。\n"
        said = "「傘なら、さっき隣の子が借りていったよ。すぐ返すって言うから、名前も聞かなかったけどさ」\n"
        self.assertFalse({"choppy", "same_ending", "clipped_talk"} & set(rules((tell + said) * 26)))


if __name__ == "__main__":
    unittest.main()
