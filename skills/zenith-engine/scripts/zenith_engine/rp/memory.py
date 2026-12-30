"""長く続いた物語の記憶。毎回の票に、日ごとの目次と、いま話に出た昔の場面を載せる。

要約を書き直していくと、古い所から消える。ここでは、返事と一緒にもらった1行を積むだけにして、書き直さない。
票に載せる行は、毎回選び直す。めったに出ない語のある行ほど、覚えておく値打ちがある。
"""
from math import log
import re

from ..base import norm
from ..lang.lexicon import Lexicon
from ..recall.index import KANJI, Index, terms

DAY = 1440
WINDOW, FOUND, OPEN, ROWS, LINE = 160, 5, 1100, 1700, 60       # 切り出す長さ／探して出す数と字数／目次の字数／1行の字数
NUMBER = {c: n for n, c in enumerate("〇一二三四五六七八九")}
AGO = re.compile(r"([0-9]+|[一二三四五六七八九十]+)日前")
NTH = re.compile(r"([0-9]+|[一二三四五六七八九十]+)日目")
FIRST = re.compile(r"初日|(?:最初|はじめ|初め|始め)の(?:日|夜|晩|朝)|(?:出会った|会った|来た)(?:日|夜|晩|時)")
BACK = {"一昨日": 2, "おととい": 2, "昨日": 1, "きのう": 1, "昨夜": 1, "ゆうべ": 1, "昨晩": 1}


def number(word):
    if word.isdigit():
        return int(word)
    tens, _, ones = word.partition("十")
    return (NUMBER.get(tens, 1) * 10 if "十" in word else 0) + NUMBER.get(ones if "十" in word else word, 0)


def days(user, today):
    """相手の言葉が指している日。0から数える。"""
    user = norm(user)
    out = {number(m[1]) - 1 for m in NTH.finditer(user)} | {today - number(m[1]) for m in AGO.finditer(user)}
    out |= {0} if FIRST.search(user) else set()
    for word, back in BACK.items():
        if word in user:
            out.add(today - back)
            user = user.replace(word, "")
    return {d for d in out if 0 <= d <= today}


def pieces(text):
    """段落をつないで、読んで分かる長さに切る。長い段落は、文の終わりで分ける。"""
    out, now = [], ""
    for line in (x[i:i + WINDOW] for row in text.split("\n") for x in (re.split(r"(?<=[。？！」])", row.strip()) if len(row.strip()) > WINDOW else [row.strip()])
                 for i in range(0, len(x) or 1, WINDOW)):
        if now and len(now) + len(line) > WINDOW:
            out, now = [*out, now], ""
        now += line
    return [*out, now] if now else out


class Memory:
    def __init__(self, session, skip):
        """skip：票にそのまま載せる、直前の回数。"""
        self.session, self.rows, at = session, [], session.doc.get("clock", 0)
        place = session.doc.get("start", {}).get("scene.place", "")
        for n, r in enumerate(session.turns(), 1):
            d = r.get("delta", {})
            at += d.get("minutes", 1)
            place = next((c["to"] for c in d.get("set", []) if c["who"] == "scene" and c["key"] == "place"), place)
            self.rows.append(dict(n=n, day=at // DAY, place=place, delta=d, user=r["user"], reply=r["reply"]))
        self.today = at // DAY
        self.past = self.rows[:-skip] if skip else self.rows
        lexicon = Lexicon(session.work.words)
        self.parts = {f"{r['n']}.{i}": t for r in self.past for i, t in enumerate([*pieces(r["reply"]), *pieces(r["user"])])}
        self.index = Index(self.parts, lexicon)
        self.lines = {r["n"]: self.line(r) for r in self.past}

    def rare(self, text):
        """めったに出ない語が、どれだけ入っているか。長い文ほど得をしないように、上から4つだけを見る。"""
        most = log(2 * len(self.parts) + 2)      # 本文に無い語は、いちばん珍しい語と同じに見る
        found = sorted((self.index.weight(t) or most for t in terms(text) if len(t) > 1 or KANJI.match(t)), reverse=True)[:4]
        return sum(found) / 4

    def called(self, who):
        """その人の名前と、この場の人たちからの呼び名。"""
        people = self.session.work.people
        return {*self.session.work.names(who), *(people[w]["calls"][who] for w in self.session.all if who in people[w].get("calls", {}))}

    def line(self, row):
        """その回を思い出すための1行。返事に付いていなければ、いちばん珍しい語のある文を使う。"""
        if row["delta"].get("line"):
            return row["delta"]["line"]
        texts = [s.strip() for s in re.split(r"(?<=[。？！」])|\n", row["reply"]) if s and len(s.strip()) > 5]
        return max(texts, key=self.rare, default=row["reply"].strip())[:LINE]

    def weight(self, row):
        d = row["delta"]
        event = 1.5 * bool(d.get("promise") or d.get("done")) + 1.0 * bool(d.get("new") or d.get("told") or d.get("know")) + 1.5 * any(f.get("big") for f in d.get("feel", []))
        return self.rare(self.lines[row["n"]]) + event

    def found(self, user):
        """いまの話に近い、昔の場面。日を指していれば、その日を先に見る。"""
        wanted, out, room, seen = days(user, self.today), [], OPEN, set()
        rows = {r["n"]: r for r in self.past}
        hits = [k for k, _ in self.index.search(user, 60)]
        if wanted:
            near = [k for k in hits if rows[int(k.split(".")[0])]["day"] in wanted]
            told = sorted((r for r in self.past if r["day"] in wanted), key=self.weight, reverse=True)[:3]
            hits = near[:2] + [max((k for k in self.parts if k.startswith(f"{r['n']}.")), key=lambda k: self.rare(self.parts[k])) for r in told] + hits
        for key in dict.fromkeys(hits):
            text = self.parts[key]
            if len(seen) >= FOUND:
                break
            if len(text) > room:
                continue
            room -= len(text)
            seen.add(key)
            row = rows[int(key.split(".")[0])]
            out.append((row["n"], f"{row['day'] + 1}日目（{row['n']}回目{'、' + row['place'] if row['place'] else ''}）：{text}"))
        return [t for _, t in sorted(out)]

    def table(self, user):
        """日ごとの目次。字数の中で、覚えておく値打ちのある行から選ぶ。指された日の行は、先に入れる。"""
        wanted, room, keep = days(user, self.today), ROWS, set()
        about = [w for who in self.session.all if any(c in user for c in self.called(who)) for w in self.called(who)]
        for row in sorted(self.past, key=lambda r: (r["day"] in wanted, self.weight(r) + 1.0 * any(w in self.lines[r["n"]] for w in about)), reverse=True):
            text = self.lines[row["n"]]
            if len(text) > room:
                break
            if text not in (self.lines[n] for n in keep):
                room -= len(text) + 1
                keep.add(row["n"])
        out = {}
        for row in self.past:
            if row["n"] in keep:
                out.setdefault(row["day"], []).append(self.lines[row["n"]])
        return [f"{day + 1}日目" + (f"（{self.today - day}日前）" if day < self.today else "（今日）") + "：" + "／".join(rows) for day, rows in out.items()]
