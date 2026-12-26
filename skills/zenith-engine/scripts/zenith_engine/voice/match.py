"""稿の台詞を、その人物の実際の台詞と突き合わせる。

1行ごとに見るのは、本人が一度も使っていない一人称・文の終わり方・敬体・呼び方と、他人の口癖、原作の丸写し。
誰の話し方に見えるかは、台詞がまとまってから見る。1行では、当たらない。
"""
from collections import Counter
from difflib import SequenceMatcher
import math

from ..lang.speakers import selves
from .book import parts
from .profile import MARKED, ending, polite, sentences

# しきい値は、公有の戯曲16作の本物の台詞と、傷を付けた台詞で決めた（evals/voice/breaks.py）。
SPOKE = 30             # この数の文を見て一度も無ければ、使わない終わり方とみなす
STYLE = 15             # 敬体か常体かが決まる文を、この数だけ見ていれば、調子が決まっているとみなす
SELF, CALL = 4, 2      # 一人称と呼び方を、この回数だけ聞いていれば、決まっているとみなす
SAME = 14              # 続けて同じなら丸写しとみなす字数
FEWEST = 6             # 誰の話し方に見えるかは、この行数から比べる


def clean(text):
    return "".join(ch for ch in text if ch.isalnum() or ch in "ー々〆")


class Match:
    def __init__(self, book):
        self.book = book
        self._parts = {}

    def line(self, who, text, to=None, cast=()):
        """1行の食い違い。[(規則, 引用, 説明)]"""
        t, out = self.book.traits(who, to), []
        if not t["lines"]:
            return out
        used = t["first"]
        word = next((w for w, _ in selves(text) if sum(used.values()) >= SELF and not used[w]), None)
        if word:
            out.append(("voice_self", word, f"本人の{t['lines']}行では " + "・".join(f"「{w}」{n}回" for w, n in used.most_common(3))))
        said = sentences(text)
        if t["sentences"] >= SPOKE:
            odd = next(((s, e) for s in said if (e := ending(s)) in MARKED and not t["ends"][e]), None)
            if odd:
                out.append(("voice_ending", odd[0][-12:], f"「{odd[1]}」で終える台詞は、本人の{t['sentences']}文に無い"))
        if t["style"] >= STYLE:
            tones = [(s, polite(s)) for s in said]
            heard = {p for _, p in tones}
            if True in heard and t["polite"] <= .02:
                out.append(("voice_polite", next(s for s, p in tones if p)[-12:], f"敬体は、本人の{t['style']}文の{t['polite']:.0%}"))
            elif heard & {True, False} == {False} and t["polite"] >= .9:
                out.append(("voice_polite", next(s for s, p in tones if p is False)[-12:], f"本人の{t['style']}文の{t['polite']:.0%}が敬体"))
        calls = self.book.calls(who)
        for target, form in self.book.addressed(text):
            known = calls.get(target) if target != who else None
            if known and sum(known.values()) >= CALL and form not in known:
                out.append(("voice_call", form, "本人は " + "・".join(f"「{w}」{n}回" for w, n in known.most_common(3))))
                break
        mine = parts(text) if t["lines"] >= SPOKE else ()
        for other in cast if mine else ():
            hit = next((p for p, n, m in self.book.habits(other, cast) if n >= 4 and m == 0 and len(p) >= 3 and p in mine), None) if other != who else None
            if hit:
                out.append(("voice_habit", hit, f"{self.book.name(other)}の口癖で、本人は言っていない"))
                break
        return out

    def copied(self, who, text):
        """原作の台詞と、続けて同じ所。(同じ字数, 原作の行)"""
        mine = clean(text)
        if len(mine) < SAME:
            return None
        if who not in self._parts:
            index = {}
            for r in self.book.rows(who):
                c = clean(r["text"])
                for i in range(0, max(0, len(c) - 6)):
                    index.setdefault(c[i:i + 7], []).append(r)
            self._parts[who] = index
        near, rows, index = Counter(), {}, self._parts[who]
        for i in range(len(mine) - 6):
            for r in index.get(mine[i:i + 7], ()):
                near[id(r)] += 1
                rows[id(r)] = r
        best = None
        for key, n in near.most_common(3):
            if n < SAME - 7:
                break
            theirs = clean(rows[key]["text"])
            size = SequenceMatcher(None, mine, theirs, autojunk=False).find_longest_match(0, len(mine), 0, len(theirs)).size
            if size >= SAME and (best is None or size > best[0]):
                best = size, rows[key]
        return best

    def whole(self, who, texts, cast):
        """まとまった台詞が、ほかの誰かの話し方に見えるなら、その人物。見えなければ None。"""
        guess = self.book.guess(cast) if len(texts) >= FEWEST else None
        if guess is None or who not in guess.vectors:
            return None
        s = guess.scores([dict(text=t) for t in texts])
        near = max((w for w in s if w != who), key=s.get)
        odd = sum(any(f[0] != "voice_habit" for f in self.line(who, t, cast=cast)) for t in texts)
        # 台詞の少ない人ほど、本人の台詞でも近さが低く出る。その分だけ、境を上げる。
        return near if s[near] - s[who] + odd / 2 > 25 / math.sqrt(len(self.book.rows(who))) + .7 else None


def said(book, sources, names=None):
    """書いた台詞を、台詞集と突き合わせる。sources は、ファイルか (名前, 文章) の組。"""
    from .gather import gather
    rows, unknown, _ = gather(sources, {**{w: sorted(book.names[w]) for w in book.by}, **(names or {})})
    return dict(compare(book, rows), 話者不明=len(unknown))


def compare(book, rows):
    """話者つきの台詞を、まとめて突き合わせる。作品フォルダの外でも使える。"""
    from ..check.rules import RULES
    match, found, by = Match(book), [], {}
    known = [r for r in rows if book.rows(r["characterId"])]
    cast = list(dict.fromkeys(r["characterId"] for r in known))
    for r in known:
        who = r["characterId"]
        by.setdefault(who, []).append(r["text"])
        hits = match.line(who, r["text"], r.get("to"), cast)
        same = match.copied(who, r["text"])
        if same:
            hits.append(("voice_copy", same[1]["text"][:40], f"{same[0]}字が続けて同じ（{same[1]['work']} {same[1]['source']}）"))
        found += [dict(場所=r["source"], 人物=book.name(who), 問題=RULES[rule][1], 語=word, 根拠=detail, 台詞=r["text"][:60]) for rule, word, detail in hits]
    for who, texts in by.items():
        near = match.whole(who, texts, cast)
        if near:
            found.append(dict(場所="全体", 人物=book.name(who), 問題=RULES["voice_other"][1], 語=book.name(near), 根拠=f"{len(texts)}行をまとめて比べた"))
    return dict(見た台詞=len(known), 台詞集に無い人物=sorted({r["character"] for r in rows if not book.rows(r["characterId"])}), 指摘=found)
