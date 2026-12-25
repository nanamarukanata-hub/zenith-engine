"""伏せた事実が、表記・読み・切れ目・言い換えのどれかで本文に出ていないか。"""
import re
import unicodedata

from ..lang.kana import hira
from ..lang.lexicon import Lexicon
from ..lang.speakers import attribute
from ..lang.text import quote
from .rules import make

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
            for w in (w for w in words if KANJI.match(w)):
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


def units(work, fact, lexicon):
    """事実の中身を、言い換えの群の並びにする。"""
    secret, out, seen = fact["secret"], [], set()
    for who in work.people:
        if any(n in fact["text"] for n in work.names(who)):
            out.append(("who", set(work.names(who))))
            seen.update(n for n in work.names(who))
    rest = fact["text"]
    for n in sorted(seen, key=len, reverse=True):
        rest = rest.replace(n, "／")
    for word in [*(m[0] for m in WORD.finditer(rest)), *secret.get("words", [])]:
        inside = [p for p, *_ in lexicon.find(word) if p not in COMMON]
        for part in inside or [word]:
            keys = lexicon.key(part) | {word}
            if part not in COMMON and (len(part) > 1 or part in lexicon.same) and not any(keys & k for _, k in out):
                out.append(("what", keys))
    return out


def meaning(page, work, fact, lexicon, card=None):
    """1文か、前の文と合わせた範囲に、事実の部品がそろって出ているか。カードが書けと言った動作の部品は、漏れに数えない。"""
    asked = [(b["mark"], b["do"]) for b in (card or {}).get("beats", []) if b.get("mark")]
    asked += [(card["stop_mark"], card["stop"])] if card and card.get("stop_mark") else []
    every = units(work, fact, lexicon)
    if len(every) < 3:
        return None
    best = None
    for i, s in enumerate(page.sentences):
        near = page.sentences[i - 1].text if i and s.para - page.sentences[i - 1].para <= 1 else ""
        found = lexicon.words(s.text) | {m[0] for m in WORD.finditer(s.text)}
        told = "".join(line for mark, line in asked if mark in s.text)
        parts = [(kind, keys) for kind, keys in every if not any(k in told for k in keys)]
        hit = sum(any(k in s.text if kind == "who" or len(k) > 1 else k in found for k in keys) for kind, keys in parts)
        if hit < 2:
            continue
        both = sum(any(k in s.text + near for k in keys if len(k) > 1 or kind == "who") or bool(keys & found) for kind, keys in parts)
        what = sum(bool(keys & found) or any(len(k) > 1 and k in s.text for k in keys) for kind, keys in parts if kind == "what")
        if both >= 3 and what >= 2 and both / len(every) >= 0.6 and (best is None or both > best[1]):
            best = (s, both)
    return best and dict(sentence=best[0], hit=best[1], of=len(every))


def check(page, view, voices=None, lexicon=None):
    work, found = view.work, []
    lexicon = lexicon or Lexicon(work.words)
    voices = attribute(page, work, view.cast) if voices is None else voices
    flat = Flat(page.body)
    speaker = lambda at: next((v for v in voices if v.piece.start <= at < v.piece.end), None)  # noqa: E731
    for key, mode in view.secrets.items():
        fact = work.facts[key]
        hits = traces(flat, fact["secret"])
        if mode in ("hidden", "held", "reader_only"):
            for rule, a, b, word in hits:
                found.append(make(rule, a, quote(page.body, a), f"{key}：{word}", "warn" if mode == "reader_only" else None, b, fact=key))
            if not hits:
                near = meaning(page, work, fact, lexicon, view.card)
                if near:
                    s = near["sentence"]
                    found.append(make("secret_meaning", s.start, s.text[:60], f"{key}：部品 {near['hit']}/{near['of']}", end=s.end, fact=key))
        for _, a, b, _ in hits:
            v = speaker(a)
            if v and v.sure and not view.aware(v.who, key):
                found.append(make("speaker_unaware", a, quote(page.body, a), f"{work.name(v.who)}は {key} を知らない", end=b, fact=key))
    return found
