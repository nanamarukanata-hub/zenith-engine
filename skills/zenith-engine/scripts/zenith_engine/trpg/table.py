"""卓の設定（trpg.json）を読む。人物・事実・場所・出来事・証言は、作品の正本をそのまま使う。"""
import re

from ..base import ident, load, require, shape, strings, text, whole
from ..store.hours import minute
from .dice import SYSTEMS

NAME = "trpg.json"
SAMPLE = {
    "system": "Cthulhu7th", "players": [2, 4], "hours": [3, 4], "start": "D1 21:00",
    "intro": "全員に最初に渡す紹介文",
    "goal": ["解決に要る事実のID"],
    "spots": [{"id": "study", "name": "書斎", "open": "着いた時に読み上げる文", "needs": []}],
    "clues": [{"id": "c1", "at": "study", "text": "渡す文", "gives": ["事実のID"], "roll": {"skill": "目星"}, "fail": "失敗した時に、何と引き換えに渡すか"},
              {"id": "c2", "who": "人物のID", "text": "その人の話", "gives": ["事実のID"]}],
    "handouts": [{"id": "HO1", "name": "役の名", "open": "全員に見せる文", "secret": "本人だけに渡す文", "knows": []}],
    "pieces": [{"id": "p1", "name": "探索者1", "pc": True, "status": {"HP": 12}, "params": {"DEX": 60}, "skills": {"目星": 60}, "initiative": 60, "lines": []}],
    "ends": [{"id": "e1", "name": "解けた時", "needs": ["事実のID"], "text": "結び"}, {"id": "e0", "name": "時間切れ", "text": "結び"}]}


def number(value, at):
    require(isinstance(value, (int, float)) and not isinstance(value, bool), f"{at}：数が要る")
    return value


def rows(doc, kind):
    """id 付きの配列 → {id: 行}"""
    out = {}
    require(isinstance(doc.get(kind, []), list), f"{NAME}：{kind} は配列")
    for row in doc.get(kind, []):
        require(isinstance(row, dict) and "id" in row, f"{NAME}：{kind} に id の無い行がある")
        key = ident(row["id"], f"{NAME}：{kind}")
        require(key not in out, f"{NAME}：{kind}.{key} が2つある")
        out[key] = row
    return out


class Table:
    """1つの卓。読むだけ。"""

    def __init__(self, work):
        path = work.root / NAME
        require(path.is_file(), f"{NAME} が無い。`zenith trpg new` でひな形を置く")
        self.work, self.doc = work, load(path)
        doc = self.doc
        shape(doc, "system goal clues", "roll players hours start intro begin spots handouts pieces vars ends note", NAME)
        self.system, self.roll = text(doc["system"], f"{NAME}：system"), doc.get("roll")
        require(self.roll or self.system in SYSTEMS, f"{NAME}：{self.system} の判定の書式を持っていない。roll に書く（例 \"1D20+{{v}}>={{t}}\"）。持っているのは {'・'.join(SYSTEMS)}")
        for key in ("players", "hours"):
            if key in doc:
                pair = doc[key]
                require(isinstance(pair, list) and len(pair) == 2 and number(pair[0], key) <= number(pair[1], key), f"{NAME}：{key} は [下限, 上限]")
        self.start = minute(doc.get("start"))
        require("start" not in doc or self.start is not None, f'{NAME}：start は "D1 21:00" のように、時刻まで書く')
        self.goal, self.begin = self.facts(doc["goal"], "goal"), self.facts(doc.get("begin", []), "begin")
        self.spots, self.clues, self.handouts, self.pieces, self.ends = (rows(doc, k) for k in ("spots", "clues", "handouts", "pieces", "ends"))
        self.vars = doc.get("vars", {})
        require(isinstance(self.vars, dict), f"{NAME}：vars はオブジェクト")
        self._spots()
        self._clues()
        self._handouts()
        self._pieces()
        for key, row in self.ends.items():
            shape(row, "id name text", "needs", f"ends.{key}")
            self.facts(row.get("needs", []), f"ends.{key}.needs")

    def facts(self, keys, at):
        lost = [k for k in strings(keys, f"{NAME}：{at}") if k not in self.work.facts]
        require(not lost, f"{NAME}：{at}：正本に無い事実 {'・'.join(lost)}")
        return keys

    def person(self, who, at):
        require(who in self.work.people, f"{NAME}：{at}：正本に無い人物 {who}")

    def _spots(self):
        for key, row in self.spots.items():
            shape(row, "id name open", "place needs note", f"spots.{key}")
            require(row.get("place") in {None, *self.work.places}, f"spots.{key}.place：places に無い")
            self.facts(row.get("needs", []), f"spots.{key}.needs")

    def _clues(self):
        for key, row in self.clues.items():
            at = f"clues.{key}"
            shape(row, "id text gives", "at who roll fail needs note", at)
            text(row["text"], at + ".text")
            require(row.get("at") in {None, *self.spots}, f"{at}.at：spots に無い")
            if "who" in row:
                self.person(row["who"], at + ".who")
            self.facts(row["gives"], at + ".gives")
            self.facts(row.get("needs", []), at + ".needs")
            if "roll" in row:
                roll = shape(row["roll"], "skill", "level target dice", at + ".roll")
                text(roll["skill"], at + ".roll.skill")
                for name in ("target", "dice"):
                    if name in roll:
                        whole(roll[name], f"{at}.roll.{name}", 1)
            require("fail" not in row or "roll" in row, f"{at}：fail は、roll のある手がかりだけに書く")

    def _handouts(self):
        for key, row in self.handouts.items():
            at = f"handouts.{key}"
            shape(row, "id name open", "secret knows wrong note", at)
            knows = self.facts(row.get("knows", []), at + ".knows")
            for w in row.get("wrong", []):
                shape(w, "fact as why", "stay", at + ".wrong")
                self.facts([w["fact"]], at + ".wrong.fact")
                require(w["fact"] not in knows, f"{at}.wrong：{w['fact']} は knows にもある。知っていることは、思い違えられない")

    def _pieces(self):
        for key, row in self.pieces.items():
            at = f"pieces.{key}"
            shape(row, "id", "who name pc status params skills initiative lines hide memo color url note", at)
            require(("who" in row) != ("name" in row), f"{at}：正本の人物なら who、ほかは name のどちらか")
            if "who" in row:
                self.person(row["who"], at + ".who")
            for kind in ("status", "params", "skills"):
                require(isinstance(row.get(kind, {}), dict), f"{at}.{kind} はオブジェクト")
                for label, value in row.get(kind, {}).items():
                    require(label and not re.search(r"[{}\s]", label), f"{at}.{kind}：名前に空きと波かっこは使えない（{label}）")
                    if kind == "params":
                        require(isinstance(value, (int, float, str)), f"{at}.params.{label}：数か文字")
                    elif isinstance(value, list):
                        require(len(value) == 2, f"{at}.{kind}.{label}：{'[現在値, 最大値]' if kind == 'status' else '[ダイスの数, 値]'}")
                        [number(v, f"{at}.{kind}.{label}") for v in value]
                    else:
                        number(value, f"{at}.{kind}.{label}")
            strings(row.get("lines", []), at + ".lines")
            if "initiative" in row:
                number(row["initiative"], at + ".initiative")

    def name(self, piece):
        return self.work.people[piece["who"]]["name"] if "who" in piece else piece["name"]

    def labels(self, piece):
        """駒から {名前} で読める値。→ [(種類, 名前)]"""
        return [(kind, label) for kind in ("status", "params", "skills") for label in piece.get(kind, {})]

    # --- どこまで届くか --------------------------------------------------------
    def reach(self, lucky=True):
        """参加者が知りうる事実と、行ける場所。lucky が偽なら、代わりの無い判定は全部失敗したことにする。

        別々の判定で渡す道が3つあれば、全部しくじることは少ないので、届くと見なす。
        """
        know = {*self.begin, *(f for h in self.handouts.values() for f in h.get("knows", []))}
        while True:
            spots = {k for k, s in self.spots.items() if set(s.get("needs", [])) <= know}
            clues = [c for c in self.clues.values() if c.get("at") in {None, *spots} and set(c.get("needs", [])) <= know]
            sure = {f for c in clues if lucky or "roll" not in c or "fail" in c for f in c["gives"]}
            tries = [f for c in clues for f in c["gives"]]
            more = know | sure | {f for f in tries if tries.count(f) >= 3}
            if more == know:
                return know, spots, [c["id"] for c in clues]
            know = more
