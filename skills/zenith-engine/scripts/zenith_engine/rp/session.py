"""1つのなりきりの続き具合。1回ごとに、変わったことだけを追記する。

巻き戻すと、その先であったことは、記憶も気持ちも無かったことになる。記録の行は消えない。
関係と気持ちの数は、ここで決める。モデルが返すのは「上がった・下がった」と理由だけ。
"""
from dataclasses import dataclass, field
from datetime import date
import json

from ..base import ZenithError, digest, ident, load, read_text, require, save, shape, strings, text, whole
from ..lang.trace import Flat, leaks
from ..store.transaction import rollback_files

START = "0" * 16
BONDS = {"trust": "信頼", "close": "親しさ", "guard": "警戒", "love": "恋しさ"}
MOODS = {"joy": "喜び", "anger": "怒り", "sad": "悲しみ", "fear": "怖れ"}
SLOTS = {"place": "いる所", "wear": "服", "hold": "持ち物", "hurt": "怪我", "body": "体の具合"}
STEP, BIG = 4, 3            # 関係は1回に4まで。大きな出来事は3倍で、作中の1日に1度
MOOD, HALF = 25, 240        # 気持ちは1回に25。作中の4時間で半分に戻る
STALE = 10                  # 同じ理由は、10回のうちに2度は効かない
DAY = 1440


@dataclass
class Now:
    minutes: int = 0
    slots: dict = field(default_factory=dict)       # (人物か scene, 項目) → 値
    bonds: dict = field(default_factory=dict)       # (誰が, 誰を, 軸) → −100〜100
    moods: dict = field(default_factory=dict)       # (誰, 気持ち) → 0〜100
    knows: dict = field(default_factory=dict)       # 人物 → 知った事実
    promises: list = field(default_factory=list)    # {"n","who","text","done"}
    news: list = field(default_factory=list)        # 話の中で出た、まだ正本でないこと
    told: list = field(default_factory=list)        # 人物が言っただけのこと。{"who","to","text","lie"}
    stopped: bool = False


def setup(work, doc):
    """始める前の取り決め。"""
    shape(doc, "me cast", "scene start limits book clock", "session.json")
    require(doc["me"] in work.people, f"me：正本に無い人物 {doc['me']}")
    require(strings(doc["cast"], "cast") and set(doc["cast"]) <= work.people.keys() and doc["me"] not in doc["cast"], "cast：AI が演じる人物を、正本の ID で書く。me は入れない")
    for key, value in doc.get("start", {}).items():
        who, _, slot = key.partition(".")
        require((who == "scene" or who in work.people) and slot in SLOTS and isinstance(value, str), f"start.{key}：「人物か scene . {'・'.join(SLOTS)}」に、言葉で書く")
    limits = shape(doc.get("limits", {}), "", "do never word fade", "limits")
    for key in ("do", "never"):
        strings(limits.get(key, []), f"limits.{key}")
    if "word" in limits:
        text(limits["word"], "limits.word（止める合言葉）")
    require(type(limits.get("fade", True)) is bool, "limits.fade は true か false")
    whole(doc.get("clock", 0), "clock（始まりの時刻。その日の0時からの分）")
    return doc


class Session:
    def __init__(self, work, name):
        self.work, self.name = work, ident(name, "RP の名前")
        self.root = work.root / "rp" / name
        require((self.root / "session.json").is_file(), f"RP「{name}」が無い。`zenith rp new {name} --me 人物 --play 人物` で始める")
        self.doc = setup(work, load(self.root / "session.json"))
        self.me, self.cast = self.doc["me"], self.doc["cast"]
        self.limits = self.doc.get("limits", {})
        self.rows, self.tail, self.broken = [], START, None
        path = self.root / "log.jsonl"
        self.size = path.stat().st_size if path.is_file() else 0
        for n, line in enumerate((x for x in read_text(path).split("\n") if x.strip()) if path.is_file() else (), 1):
            try:
                row = json.loads(line)
                shape(row, "n prev op on", "user reply delta to why model", f"log.jsonl {n}行目")
            except json.JSONDecodeError as error:
                raise ZenithError(f"log.jsonl {n}行目が読めない：{error}") from None
            if self.broken is None and (row["n"] != n or row["prev"] != self.tail):
                self.broken = n
            self.tail = digest(line)[:16]
            self.rows.append(row)
        self._out = {}          # 文 → その文で口に出された秘密

    @property
    def all(self):
        return [self.me, *self.cast]

    # --- 記録 ---
    def add(self, op, **data):
        require(self.broken is None, f"log.jsonl は {self.broken}行目で鎖が切れている。手で書き換えた行を戻すまで、続けられない")
        row = {"n": len(self.rows) + 1, "prev": self.tail, "op": op, "on": date.today().isoformat(), **{k: v for k, v in data.items() if v is not None}}
        line, path = json.dumps(row, ensure_ascii=False, separators=(",", ":")), self.root / "log.jsonl"
        with rollback_files(self.work.root, [], [path]):
            require((path.stat().st_size if path.is_file() else 0) == self.size, "この RP は、ほかの窓で進んでいる。開き直してから続ける")
            with path.open("a", encoding="utf-8", newline="\n") as stream:
                stream.write(line + "\n")
            self.size = path.stat().st_size
        self.tail = digest(line)[:16]
        self.rows.append(row)
        return row

    def live(self):
        """いま生きている行。巻き戻した先は除く。"""
        out = []
        for row in self.rows:
            if row["op"] == "undo":
                out = [r for r in out if r["n"] < row["to"]]
            else:
                out.append(row)
        return out

    def turns(self):
        return [r for r in self.live() if r["op"] == "turn"]

    def undo(self, count=1):
        past = self.turns()
        require(1 <= count <= len(past), f"巻き戻せるのは、1〜{len(past)}回")
        return self.add("undo", to=past[-count]["n"])

    # --- 積み上げ ---
    def now(self, turns=None):
        """いまの状態。turns を渡すと、そこまでの状態。"""
        s = Now(minutes=self.doc.get("clock", 0))
        for key, value in self.doc.get("start", {}).items():
            who, _, slot = key.partition(".")
            s.slots[who, slot] = value
        whys, big = [], {}
        for i, row in enumerate(self.live() if turns is None else turns):
            if row["op"] in ("stop", "go"):
                s.stopped = row["op"] == "stop"
                continue
            d = row.get("delta", {})
            spent = d.get("minutes", 1)
            s.minutes += spent
            s.moods = {k: v * .5 ** (spent / HALF) for k, v in s.moods.items()}
            for c in d.get("set", []):
                s.slots[c["who"], c["key"]] = c["to"]
            moved = set()
            for f in d.get("feel", []):
                key, sign = (f["who"], f.get("to"), f["axis"]), 1 if f["dir"] == "up" else -1
                if key in moved or any(k == key and w == f["why"] and i - at <= STALE for at, k, w in whys):
                    continue
                moved.add(key)
                whys.append((i, key, f["why"]))
                if f["axis"] in MOODS:
                    s.moods[key[0], key[2]] = min(100, max(0, s.moods.get((key[0], key[2]), 0) + sign * MOOD))
                    continue
                v, step = s.bonds.get(key, 0), STEP
                if f.get("big") and big.get(key) != s.minutes // DAY:
                    big[key], step = s.minutes // DAY, STEP * BIG
                # 端へ行くほど動きにくい。戻る時は、そのまま動く。
                s.bonds[key] = min(100, max(-100, v + sign * step * (1 - abs(v) / 100 if v * sign > 0 else 1)))
            for c in d.get("know", []):
                for who in c["who"]:
                    s.knows.setdefault(who, set()).add(c["fact"])
            for c in d.get("promise", []):
                s.promises.append(dict(n=len(s.promises) + 1, who=c["who"], text=c["text"], done=False))
            for n in d.get("done", []):
                if n <= len(s.promises):
                    s.promises[n - 1]["done"] = True
            s.news += [x for x in d.get("new", []) if x not in s.news]
            s.told += [x for x in d.get("told", []) if x not in s.told]
        return s

    def said(self):
        """話の中で、実際に書かれた文。"""
        return [t for r in self.turns() for t in (r["user"], r["reply"])]

    def spoken(self, line):
        """その文で、口に出された秘密。同じ文は、読み直さない。"""
        if line not in self._out:
            flat = Flat(line)
            self._out[line] = frozenset(k for k, f in self.work.facts.items() if "secret" in f and leaks(flat, f["secret"]))
        return self._out[line]

    def aware(self, user=""):
        """人物 → 知っている事実。始めから知っている物、伝わった物、目の前で口に出された物。"""
        extra, out = self.now().knows, {}
        heard = set().union(*map(self.spoken, [*self.said(), user]))
        for who in self.all:
            out[who] = {k for k, f in self.work.facts.items() if f.get("known", ["*"]) == ["*"] or who in f["known"]} | extra.get(who, set()) | heard
        return out


def tidy(session, delta):
    """モデルが返した変化を、使える形だけに絞る。→（変化, 使わなかった物と理由）。数を書いてきても、受け取らない。"""
    work, out, left = session.work, {}, []
    require(isinstance(delta, dict), "変化は、オブジェクトで返す")
    people = {n: who for who in session.all for n in [who, *work.names(who)]}

    def person(value, where):
        require(value in people, f"{where}：この場にいない人物 {value!r}")
        return people[value]

    def group(value, where):
        return [person(v, where) for v in ([value] if isinstance(value, str) else value)]

    def words(value, where):
        require(len(text(value, where)) <= 120, f"{where}：120字以内")
        return value

    def feel(r):
        shape(r, "who axis dir why", "to big", "feel")
        require(r["axis"] in BONDS or r["axis"] in MOODS, f"feel.axis：{'・'.join([*BONDS, *MOODS])}")
        require(r["dir"] in ("up", "down"), "feel.dir は up か down。数は、エンジンが決める")
        row = dict(who=person(r["who"], "feel.who"), axis=r["axis"], dir=r["dir"], why=words(r["why"], "feel.why"))
        require(row["who"] != session.me, "feel.who：利用者の人物の気持ちは、利用者が決める")
        if r["axis"] in BONDS:
            row["to"] = person(r.get("to"), "feel.to")
            require(row["to"] != row["who"], "feel.to：相手が自分になっている")
            row.update({"big": True} if r.get("big") is True else {})
        return row

    def put(r):
        shape(r, "who key to", "", "set")
        require(r["key"] in SLOTS, f"set.key：{'・'.join(SLOTS)}")
        return dict(who="scene" if r["who"] == "scene" else person(r["who"], "set.who"), key=r["key"], to=words(r["to"], "set.to"))

    def know(r):
        shape(r, "who fact", "", "know")
        require(r["fact"] in work.facts, f"know.fact：正本に無い事実 {r['fact']!r}")
        return dict(who=group(r["who"], "know.who"), fact=r["fact"])

    def promise(r):
        shape(r, "who text", "", "promise")
        return dict(who=group(r["who"], "promise.who"), text=words(r["text"], "promise.text"))

    def told(r):
        shape(r, "who to text", "lie", "told")
        return dict(who=person(r["who"], "told.who"), to=group(r["to"], "told.to"), text=words(r["text"], "told.text"), **({"lie": True} if r.get("lie") is True else {}))

    kinds = dict(set=put, feel=feel, know=know, promise=promise, told=told, new=lambda v: words(v, "new"), done=lambda v: whole(v, "done", 1))
    for key, value in delta.items():
        if key == "minutes" and type(value) is int and 0 <= value <= 30 * DAY:
            out[key] = value
        elif key == "line" and isinstance(value, str) and value.strip():
            out[key] = value.strip().replace("\n", " ")[:60]
        elif key not in kinds or not isinstance(value, list):
            left.append(f"{key}：使わない項目か、形が違う")
        else:
            for row in value[:20]:
                try:
                    out.setdefault(key, []).append(kinds[key](row))
                except (ZenithError, TypeError) as error:
                    left.append(str(error))
    return out, left


def create(work, name, doc):
    root = work.root / "rp" / ident(name, "RP の名前")
    require(not root.exists(), f"rp/{name} は、もうある")
    setup(work, doc)
    save(root / "session.json", doc)
    return Session(work, name)


def level(value, kind):
    """数を、言葉に直す。モデルには、数を見せない。"""
    if kind in MOODS:
        return "強い" if value >= 60 else "ある" if value >= 30 else "少しある" if value >= 10 else ""
    side = "とても強い" if abs(value) >= 60 else "強い" if abs(value) >= 35 else "育ってきた" if abs(value) >= 15 else "芽がある" if abs(value) >= 4 else ""
    return side and (side if value > 0 else {"とても強い": "無い。取り返しがつかないほど失った", "強い": "失っている", "育ってきた": "下がっている", "芽がある": "少し下がった"}[side])


def clock(minutes):
    return f"{minutes // DAY + 1}日目 {minutes % DAY // 60}時{minutes % 60:02d}分"
