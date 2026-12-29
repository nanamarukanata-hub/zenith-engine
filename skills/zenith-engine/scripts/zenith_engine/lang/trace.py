"""語が、表記・読み・切れ目を変えて本文に出ていないかを探す。"""
import re
import unicodedata

from .kana import hira

KANJI = re.compile(r"^[一-龠々]+$")
WORD = re.compile(r"[一-龠々]+|[ァ-ヴー]{2,}")
# どの文にも出るため、重なっても証拠にならない語。
COMMON = set("年 月 日 時 人 事 物 中 前 後 上 下 所 方 間 今 何 一 二 三 五 十 夜 朝 昼 者 自分 時間 場所 以前 本当 実際 今日 昨日".split())


class Flat:
    """空白・改行・全角半角の違いを消した本文と、元の位置の対応表。"""

    def __init__(self, body):
        self.body, chars, self.at = body, [], []
        for i, ch in enumerate(body):
            for c in unicodedata.normalize("NFKC", ch).casefold():
                if not c.isspace() and c not in "・｜《》":
                    chars.append(c)
                    self.at.append(i)
        self.text = "".join(chars)
        self.kana = hira(self.text)

    def find(self, pattern, kana=False):
        for m in re.finditer(pattern, self.kana if kana else self.text):
            yield self.at[m.start()], self.at[m.end() - 1] + 1


def plain(word):
    return "".join(c for c in unicodedata.normalize("NFKC", word).casefold() if not c.isspace() and c != "・")


def traces(flat, secret):
    """(規則, 開始, 終了, 語)。同じ場所は、強い証拠を1つだけ残す。"""
    out, taken = [], set()

    def add(rule, spans, word):
        for a, b in spans:
            if not any(x in taken for x in range(a, b)):
                taken.update(range(a, b))
                out.append((rule, a, b, word))

    words = [plain(w) for w in [*secret.get("words", []), *secret.get("alias", [])]]
    for w in words:
        add("secret_word", flat.find(re.escape(w)), w)
    for r in secret.get("read", []):
        r = hira(plain(r))
        if len(r) >= 3:
            add("secret_reading", flat.find(re.escape(r), kana=True), r)
            # 「改ざん」「かい竄」のような交ぜ書き
            for w in (w for w in words if KANJI.match(w) and len(w) > 1):
                mixed = [w[:i] + r[k:] for i in range(1, len(w)) for k in range(1, len(r) - 1)] + [r[:k] + w[i:] for i in range(1, len(w)) for k in range(2, len(r))]
                add("secret_reading", flat.find("|".join(map(re.escape, mixed)), kana=True), w)
    for w in words:
        if KANJI.match(w) and len(w) >= 3:
            # 送り仮名や助詞を挟んだ「通信の筒」。漢字2字の語は偶然の並びが多いので、「の」1字だけを見る。
            add("secret_split", flat.find("[ぁ-んァ-ヶー]{0,3}".join(map(re.escape, w))), w)
            add("secret_near", flat.find(re.escape(w[:2]) + "[^。、「」]{1,4}" + re.escape(w[2:])), w)
            # 「星読師」を「星を読む男」と開いた書き方
            add("secret_near", flat.find(re.escape(w[0]) + "[をのにがで]" + re.escape(w[1])), w)
        elif KANJI.match(w) and len(w) == 2:
            add("secret_near", flat.find("の".join(map(re.escape, w))), w)
        elif len(re.findall(r"[一-龠々]", w)) >= 2 and re.search(r"[ぁ-ん]", w) and "の" not in w:
            # 「書き、換えた」のように、熟した動詞を切り離した書き方
            head, tail = re.fullmatch(r"(.+?[ぁ-ん]+)([一-龠々].*)|(.*)", w).group(1, 2)
            if tail:
                add("secret_near", flat.find(re.escape(head) + "[^。「」]{1,6}" + re.escape(tail)), w)
        elif "の" in w[1:-1]:
            add("secret_near", flat.find("[^。、「」]{1,8}".join(map(re.escape, w.split("の")))), w)
    return out
