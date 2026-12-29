"""原作資料を引く。いまの時点と版で、使える行・まだ先の行・もう終わった行に分ける。"""
from collections import defaultdict
from dataclasses import dataclass, field
import json
import re

from ..base import ZenithError, norm, read_text, require
from ..store.timeline import ended, point, reached, stage, tick

GRADE = {"official": "公式", "spec": "仕様", "guess": "推測", "if": "IF", "dropped": "廃棄", "": "区分なし"}
FIRM = ("official", "")          # 作中の事実として使ってよい区分
SOLID = "一-龠々ァ-ヴー"
HONOR = "さん|さま|様|くん|君|ちゃん|たん|殿|氏|先生|先輩|嬢|坊|っち"
# 名前のすぐ後ろに付く肩書き。「如月監督官」は如月のこと、「縞模様」は縞のことではない。
TITLE = rf"(?:{HONOR}|[一-龠々]{{0,4}}(?:官|長|師|士|員|王|卿|将|佐|尉|姫|教授|博士|監督|殿下|陛下|閣下|刑事|警部|隊長))"


@dataclass
class Row:
    id: str
    kind: str
    work: str
    who: str = ""
    to: str = ""
    attr: str = ""
    say: str = ""
    text: str = ""
    limit: str = ""
    words: list = field(default_factory=list)
    known: dict = None          # {人物: 知った時点}。None は、誰が知っていてもよい
    at: tuple = None
    until: tuple = None
    ver: str = ""
    grade: str = ""
    src: str = ""
    note: str = ""
    when: str = ""              # 資料に書いてある通りの時点

    def label(self):
        """指摘に出す出所。「公式・第5章 第1節」。"""
        return "・".join(x for x in (GRADE.get(self.grade, self.grade), self.ver, self.src) if x)


def short(name, aka):
    """「凪野ツバメ」と「ツバメ」から「凪野」を、「アリス・リデル」から「アリス」と「リデル」を出す。"""
    out = {w for w in re.split(r"[・＝=\s　]", name) if len(w) > 1}
    for a in aka:
        if a in name and a != name:
            out.add(name[len(a):] if name.startswith(a) else name[:-len(a)] if name.endswith(a) else a)
    m = re.fullmatch(r"([一-龠々]{1,3})([ァ-ヴー]{2,}|[ぁ-ん]{2,})", name)
    return {w for w in out | (set(m.groups()) if m else set()) if len(w) > 1}


class Lore:
    def __init__(self, rows, clocks=None, names=None):
        """clocks は {原作名: 時点}。版も選ぶなら {原作名: {"at": 時点, "ver": 版}}。names は、作品の人物ID → 呼び名。"""
        self.now, self.ver, self.when, self.troubles, self.rows = {}, {}, {}, [], []
        for title, value in (clocks or {}).items():
            self.now[title], self.ver[title], self.when[title] = tick(value, f"{title}の時点")
        self.names, self.self, self.home = {}, defaultdict(set), {}
        self.owner = {}
        for who, words in (names or {}).items():
            self._call(who, words)
        people = [r for r in rows if r["kind"] == "person"]
        for r in people:
            who = next((self.owner[w] for w in (r["who"], *r.get("aka", [])) if self.owner.get(w)), r["who"])
            self._call(who, [r["who"], *r.get("aka", []), *short(r["who"], r.get("aka", []))])
            self.self[who] |= set(r.get("self", []))
        self.rows = [self._row(r) for r in rows]
        for r in self.rows:
            if r.who:
                self.home.setdefault(r.who, r.work)
        self.by = defaultdict(list)
        for r in self.rows:
            self.by[r.kind].append(r)
        self._kept = {}

    def _call(self, who, words):
        mine = self.names.setdefault(who, [])
        for w in words:
            if w and w not in mine:
                mine.append(w)
                self.owner[w] = None if self.owner.get(w, who) != who else who
        mine.sort(key=len, reverse=True)

    def person(self, word):
        """名前から人物を引く。資料に初めて出る名前なら、その名前の人物を足す。"""
        if not word:
            return ""
        if word in self.names:
            return word
        if self.owner.get(word):
            return self.owner[word]
        bare = re.sub(rf"(?:{HONOR})$", "", word)
        if self.owner.get(bare):
            return self.owner[bare]
        self._call(word, [word, *short(word, [])])
        return word

    def _time(self, r, value, what):
        try:
            return point(value, what)
        except ZenithError as error:
            self.troubles.append((r["id"], str(error)))
            return None

    def _row(self, r):
        known = None
        if r.get("known") and set(r["known"]) & {"*", "全員", "誰でも"} == set():
            known = {}
            for entry in r["known"]:
                name, _, when = re.sub("：", ":", entry).partition(":")
                known[self.person(name.strip())] = self._time(r, when.strip(), "知った時点") if when.strip() else None
        return Row(id=r["id"], kind=r["kind"], work=r.get("work", ""), who=self.person(r.get("who", "")), to=self.person(r.get("to", "")), attr=r.get("attr", ""), say=r.get("say", ""),
                   text=r.get("text", ""), limit=r.get("limit", ""), words=r.get("words", []), known=known, at=self._time(r, r.get("at"), "時点"), until=self._time(r, r.get("until"), "終わり"),
                   ver=r.get("ver", ""), grade=r.get("class", ""), src=r.get("src", ""), note=r.get("note", ""), when=str(r.get("at", "")))

    def name(self, who):
        return next((w for w in self.names.get(who, []) if w != who and who.isascii()), who) if who else ""

    def clock(self, row):
        return self.now.get(row.work)

    def phase(self, row):
        """now いま使える／later まだ先／past もう終わった／off 選んだ版ではない／unsure もう起きたか決められない出来事。"""
        chosen, now = self.ver.get(row.work), self.clock(row)
        if chosen and row.ver and norm(row.ver) != norm(chosen):
            return "off"
        if row.kind == "event" and row.at and stage(row.when, self.when.get(row.work)) == "unsure":
            return "unsure"
        return "later" if not reached(row.at, now) else "past" if ended(row.until, now) else "now"

    def get(self, kind, phase="now", **want):
        """その種類の行。phase を None にすると、版だけを見て、時点では絞らない。"""
        return [r for r in self.by[kind] if all(getattr(r, k) == v for k, v in want.items()) and (self.phase(r) in (phase,) if phase else self.phase(r) != "off")]

    def aware(self, row, who):
        """いまの時点で、その人が知っているか。"""
        return row.known is None or who in row.known and reached(row.known[who], self.clock(row))

    def works(self):
        """[(原作名, 時点, 版)]。時点が空なら、先の出来事を止められない。"""
        return [(w, self.when.get(w, ""), self.ver.get(w, "")) for w in dict.fromkeys(r.work for r in self.rows)]

    def debut(self, who):
        """初登場を書いた人物の行。複数の行があれば、いちばん早いもの。書かれていなければ None。"""
        if "debut" not in self._kept:
            first = {}
            for r in self.get("person", None):
                old = first.get(r.who, r)
                first[r.who] = None if old is None or r.at is None else min(old, r, key=lambda x: x.at)
            self._kept["debut"] = first
        return self._kept["debut"].get(who)

    def units(self, row, lexicon):
        """行の文を部品に分けたもの。何度も使うので、一度だけ分ける。"""
        from .mention import units
        key = ("units", row.id)
        if key not in self._kept:
            self._kept[key] = units(row.text, self, lexicon)
        return self._kept[key]

    def pattern(self):
        """本文から人物の名を拾う形。漢字や片仮名の並びの途中には当てない。"""
        if "pattern" not in self._kept:
            words = sorted((w for w, who in self.owner.items() if who), key=len, reverse=True)
            solid = [w for w in words if re.search(f"[{SOLID}]", w)]
            soft = [w for w in words if w not in solid and len(w) > 1]
            either = lambda ws: "|".join(map(re.escape, ws)) or "(?!)"  # noqa: E731
            self._kept["pattern"] = re.compile(f"(?<![{SOLID}])(?P<a>{either(solid)})(?P<x>{HONOR})?(?=[^{SOLID}]|$|{TITLE})|(?<![ぁ-ん])(?P<b>{either(soft)})(?=(?P<y>{HONOR})|[はがをにのもと、。！？!?…―]|$)")
        return self._kept["pattern"]

    def named(self, text):
        """[(人物, 開始, 終了, 敬称まで含めた形)]。1字の名は、肩書きの前では数えない。"""
        out = []
        for m in self.pattern().finditer(text):
            word = m["a"] or m["b"]
            tail = m["x"] or m["y"] or ""
            if len(word) == 1 and not tail and re.match(f"[{SOLID}]", text[m.end():m.end() + 1]):
                continue
            out.append((self.owner[word], m.start(), m.start() + len(word) + len(tail), word + tail))
        return out


def read(paths):
    out = []
    for path in paths:
        for n, line in enumerate(read_text(path).split("\n"), 1):
            if line.strip():
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    raise ZenithError(f"{path} {n}行目：JSON として読めない") from None
                require(isinstance(row, dict) and row.get("kind") and row.get("id"), f"{path} {n}行目：kind と id が要る。`zenith lore gather` で作り直す")
                out.append(row)
    return out


def load(paths, title=""):
    """読み込み済みの JSONL でも、元の表でも受ける。(資料の行, 読めなかった行)"""
    from .gather import gather
    rows, left = [], []
    for path in paths:
        first = next((x for x in read_text(path).split("\n") if x.strip()), "") if str(path).endswith(".jsonl") else ""
        if '"id"' in first and '"kind"' in first:
            rows += read([path])
        else:
            more, less, _ = gather([path], title)
            rows, left = rows + more, left + less
    return rows, left


def of(work):
    """作品フォルダの lore/ にある原作資料。無ければ None。1つの作品につき、1度だけ読む。"""
    if not hasattr(work, "_lore"):
        folder = work.root / "lore"
        files = sorted(folder.glob("*.jsonl")) if folder.is_dir() else []
        work._lore = Lore(read(files), work.config.get("clocks", {}), {who: work.names(who) for who in work.people}) if files else None
    return work._lore
