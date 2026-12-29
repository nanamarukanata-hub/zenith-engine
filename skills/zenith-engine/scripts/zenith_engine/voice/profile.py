"""話し方を、実際の台詞から数える。印象でなく、件数で示す。"""
from collections import Counter
import math
import re

from ..lang.speakers import FORM, selves
from ..lang.text import bare

EDGE = re.compile(r"[^ぁ-んー一-龠々〆ヵヶァ-ヴ]")
CUT = re.compile(r"[。！？!?\n]+|(?<=[…‥])(?=[^…‥])")
TAIL = "…‥、・―—～〜♪♡☆「」『』（）() 　"
# 文の終わり方。上から順に見て、最初に当たったものに入れる。
ENDINGS = [(name, re.compile(f"(?:{pattern})$")) for name, pattern in (
    ("ござる", "ござ(?:る|らぬ|った)[かなよ]?|候|そうろう"),
    ("っす", "っす(?:か|ね|よ|よね|わ|けど)?"),
    ("かしら", "かしら(?:ね)?"),
    ("わ・わよ", "(?:[うくすつぬむるぐぶいただ]|です|ます|ません)わ(?:よ|ね|よね|え|ぁ)?"),
    ("ですの", "(?:です|ます|まし|でし)(?:の|のよ|のね|もの|てよ)|(?:くて|まして|でして)よ"),
    ("敬体", "(?:(?:です|ます|でした|ました|ません|ませんでした|でしょう?|ましょう?|まし|ください|下さい|ませ)(?:か|ね|よ|な|が|から|けど|けれど|けれども|とも|し|って|よね|かね|かな|ねえ|さ|のに|ので)*)"),
    ("じゃ・のう", "(?<=[^それこあどん、])じゃ(?:な|の|のう|ろ|ろう|よ|て|わい|が|から)?|んじゃ(?:な|の|のう|よ|が)?|(?<![あそこ])のう|わい|わいの|(?:て|と)おる(?:よ|ぞ|わ|な)?|ぬ(?:わ|ぞ)"),
    ("ぜ", "ぜ(?:え|ぇ)?"),
    ("ぞ", "(?<!どう)ぞ(?:え|ぇ|よ)?"),
    ("関西", "やん(?:か|け)?|(?<![てでお])や(?:で|ろ|ろか|ろう|な|ねん)|ねん(?:な|で)?|(?<=[らかさたなまばえけせてねめれげべき])へん(?:か|わ|で|の)?|はる(?:わ|の|で)?|さかい|おます|どす(?:え|な)?|(?:そう|せ|なん|[一-龠々ァ-ヴー])や"),
    ("べ・だべ", "べ(?:え|さ|よ|な|か)?|だに|ずら|だっぺ|っぺ"),
    ("九州", "ばい|ばってん|けんね|ごたる|とっと(?:よ|ね)?"),
    ("のよ・なの", "(?:の|なの|もの|もん)(?:よ|ね|よね|に)?|こと(?:よ|ね)"),
    ("のだ", "(?:の|ん)だ(?:よ|な|ね|が|ぞ|から|けど)?|のである|のだった"),
    ("さ", "さ(?:あ|ぁ)?"),
    ("だ", "(?:だ|である|だった)(?:よ|な|ね|が|ろ|ろう|から|けど|って|よな|よね|なあ|ねえ)?"),
)]
# 使う人が限られる終わり方。使わない人の台詞に出れば、声が崩れたと言える。
MARKED = {"ござる", "っす", "かしら", "わ・わよ", "ですの", "じゃ・のう", "ぜ", "ぞ", "関西", "べ・だべ", "九州"}
AFTER = "(?:わ|の|のよ|もの|か|ね|よ|な|が|から|けど|けれど|けれども|とも|し|って|かしら|さ|のに|ので|え|ぇ|ねえ|なあ)*$"
POLITE = re.compile("(?:です|でした|でしょう?|ます|ました|ません|ましょう?|まし|下さい|ください|ませ|ござい)" + AFTER)
PLAIN = re.compile("(?:だ|だった|だろう?|である|ない|なかった|[いきぎしじちにひびみりえけげせぜてでねべめれっん見来着寝出居得似](?:た|だ)|[うくすつむるぐぶ])" + "(?:わ|の|のよ|か|ね|よ|な|が|から|けど|けれど|けれども|し|って|さ|のに|ので|え|ぇ|ねえ|なあ|ぜ|ぞ|い)*$|(?:ぜ|ぞ|なの|だい|かい)$")
NEITHER = re.compile("(?:ありがとう|おはよう|どう|そう|もう|さよう|こう|ああ|なる|おう|よう|いう)$")


def sentences(text):
    return [s for s in (x.strip(TAIL) for x in CUT.split(bare(text))) if s]


def ending(sentence):
    """文の終わり方の名前。どれでもなければ None。"""
    return next((name for name, pattern in ENDINGS if pattern.search(sentence)), None)


def polite(sentence):
    """敬体なら True、常体なら False、相づちや言いさしで決められなければ None。"""
    if POLITE.search(sentence):
        return True
    return False if PLAIN.search(sentence) and not NEITHER.search(sentence) else None


def grams(text):
    """2〜4字の並び。行の始めは ^、終わりは $。数字と空白は話し方に入れない。"""
    t = "^" + re.sub(r"[0-9０-９]+", "0", re.sub(r"\s", "", text)) + "$"
    return [t[i:i + n] for n in (2, 3, 4) for i in range(len(t) - n + 1)]


def thin(rows, limit):
    """多すぎる台詞を、前から後ろまで均等に間引く。"""
    return rows if len(rows) <= limit else [rows[i * len(rows) // limit] for i in range(limit)]


class Guess:
    """誰の話し方に近いか。字の並びの重みを、人ごとに比べる。

    句読点や行の端を含む並びは2倍に数える。話題の語よりも、切り出し方と止め方に人が出る。
    重みと字数は、公有の戯曲16作の話者当てで決めた（evals/voice）。
    """

    def __init__(self, known, limit=1500):
        counts, seen, total = {}, Counter(), 0
        for who, rows in known.items():
            c = counts[who] = Counter()
            for r in thin(rows, limit):
                g = grams(r["text"])
                c.update(g)
                seen.update(set(g))
                total += 1
        self.idf = {g: math.log(1 + total / n) * (2 if EDGE.search(g) else 1) for g, n in seen.items()}
        self.vectors = {who: self.vector(c) for who, c in counts.items()}

    def vector(self, counts):
        v = {g: (1 + math.log(n)) * self.idf[g] for g, n in counts.items() if g in self.idf}
        size = math.sqrt(sum(x * x for x in v.values())) or 1
        return {g: x / size for g, x in v.items()}

    def scores(self, rows):
        v = self.vector(Counter(g for r in rows for g in grams(r["text"])))
        return {who: sum(x * p[g] for g, x in v.items() if g in p) * 100 for who, p in self.vectors.items()}


def traits(rows):
    """数えられる特徴。lines は台詞の数、sentences は文の数、style は敬体と常体が決まる文の数。"""
    first, ends, said, tone = Counter(), Counter(), 0, Counter()
    for r in rows:
        first.update({w for w, _ in selves(r["text"])})
        for s in sentences(r["text"]):
            said += 1
            ends[ending(s)] += 1
            tone[polite(s)] += 1
    n = max(1, len(rows))

    def rate(marks):
        return round(sum(any(c in r["text"] for c in marks) for r in rows) / n, 3)

    style = tone[True] + tone[False]
    return dict(lines=len(rows), sentences=said, chars=round(sum(len(r["text"]) for r in rows) / n, 1), first=first, ends=ends,
                style=style, polite=round(tone[True] / max(1, style), 3), exclaim=rate("！!"), question=rate("？?"), pause=rate("…‥"))


__all__ = ["FORM", "MARKED", "Guess", "ending", "grams", "polite", "sentences", "thin", "traits"]
