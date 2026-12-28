"""小説の本文に、顔文字を入れない。"""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/zenith-engine/scripts"))
from zenith_engine.check import style  # noqa: E402
from zenith_engine.lang.text import Page  # noqa: E402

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


if __name__ == "__main__":
    unittest.main()
