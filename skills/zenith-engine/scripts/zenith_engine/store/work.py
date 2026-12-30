"""作品フォルダを読む。人が読めるファイルが正本で、ここでは書き換えない。"""
from pathlib import Path
import re

from ..base import ZenithError, digest, ident, load, read_text, require, save, shape, strings, text, whole
from .hours import read_events, read_places
from .journal import Journal
from .transaction import settle
from .timeline import clock, moment, place, point, span, tick, upto  # noqa: F401

KINDS = ("people", "facts", "threads", "words", "stock", "sources", "rules", "places", "roads", "events", "says")
THREADS = ("clue", "promise", "question", "deadline", "motif")
LEVEL = {"fan": 0, "archive": 1, "official": 2, "approved": 3}
LAYER = {"canon": 0, "own": 1, "if": 2}
BRANCH = "main"


def wrong(row, to, people, at):
    """思い込み1件。誰が、何だと思っているか。誰かに言われたのか（lie）、自分で取り違えたのか（mistake）、書き方でそう見せるのか（trick）。"""
    shape(row, f"{to} as kind why", "by beat fact", at)
    text(row["as"], at + ".as")
    text(row["why"], at + ".why")
    require(row[to] and set(strings(row[to], f"{at}.{to}")) <= people, f"{at}.{to}：知らない相手がいる")
    require(row["kind"] in ("lie", "mistake", "trick"), f"{at}.kind：lie（嘘）・mistake（思い違い）・trick（読者にそう見せる）")
    require((row["kind"] == "lie") == ("by" in row), f"{at}：嘘（lie）には、誰の嘘か（by）を書く。嘘でなければ by は要らない")
    require(row.get("by") in {None, *people} - {"reader"}, f"{at}.by：知らない人物")


def find(path="."):
    here = Path(path).resolve()
    for folder in (here, *here.parents):
        if (folder / "zenith.json").is_file():
            return folder
    raise ZenithError("作品フォルダが見つからない。`zenith new フォルダ名` で作る")


def create(path, title, **config):
    root = Path(path)
    require(not (root / "zenith.json").exists(), f"{root}：すでに作品がある")
    doc = {"schema": 2, "title": text(title, "title"), "person": "third",
           "style": "三人称一元、常体。", "length": [2000, 4000], "branch": BRANCH, "commercial": False}
    doc.update({k: v for k, v in config.items() if v is not None})
    check_config(doc)
    for folder in ("canon", "plan/proposals", "drafts", "accepted", "reports"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    save(root / "zenith.json", doc)
    return root


def check_config(doc):
    shape(doc, "schema title", "form person style length branch branches clocks strict commercial derivative language "
          "start_after author publisher identifier chapters reader rules habits memory rating models", "zenith.json")
    require(doc["schema"] == 2, "zenith.json：schema は 2。1.x のファイルは `zenith migrate` で変換する")
    text(doc["title"], "title")
    require(doc.get("form", "novel") == "novel", "zenith.json：台本の作品は扱わない。書けるのは、地の文のある小説だけ")
    require(doc.get("person", "third") in ("first", "third", "second", "free"), "zenith.json：person は first・third・second・free")
    span(doc.get("length", [1, 10**6]), "zenith.json：length")
    branches = doc.get("branches", {})
    require(isinstance(branches, dict), "zenith.json：branches はオブジェクト")
    for name, row in branches.items():
        ident(name, "branches")
        shape(row, "from at", "note", f"branches.{name}")
        require(row["from"] == BRANCH or row["from"] in branches, f"branches.{name}：元の分岐が無い")
        place(row["at"], f"branches.{name}.at")
    for name in branches:
        seen, now = set(), name
        while now in branches:
            require(now not in seen, f"branches.{name}：元をたどると循環する")
            seen.add(now)
            now = branches[now]["from"]
    require(doc.get("branch", BRANCH) in {BRANCH, *branches}, "zenith.json：branch が branches に無い")
    chapters = doc.get("chapters", {})
    require(isinstance(chapters, dict) and all(k.isdigit() and isinstance(v, str) for k, v in chapters.items()), 'zenith.json：chapters は {"1": "章の題"} の形')
    for key in ("author", "publisher", "identifier", "language"):
        if key in doc:
            text(doc[key], f"zenith.json：{key}")
    whole(doc.get("memory", 1), "zenith.json：memory（一度読んだことを覚えている字数）", 1)
    strings(doc.get("habits", []), "zenith.json：habits（前に書いた作品のフォルダか本文ファイル）")
    require(doc.get("rating", "all") in ("all", "r15", "adult"), "zenith.json：rating は all（全年齢）・r15・adult（成人向け）")
    for name, row in doc.get("models", {}).items():
        require(re.fullmatch(r"rp(?:\.(?:all|r15|adult))?", name), "zenith.json：models の名は rp・rp.all・rp.r15・rp.adult")
        shape(row, "", "via model url command", f"models.{name}")
        require(row.get("via", "local") in ("local", "command"), f"models.{name}.via は local か command")
        for key in row:
            text(row[key], f"models.{name}.{key}")
    require(isinstance(doc.get("clocks", {}), dict), 'zenith.json：clocks は {"原作の名前": "第12話"} の形')
    for name, limit in doc.get("clocks", {}).items():
        text(name, "clocks")
        tick(limit, f"clocks.{name}")
    return doc


class Work:
    """1つの作品。読むだけで、書き込みは journal と flow が受け持つ。"""

    def __init__(self, root):
        self.root = Path(root).resolve()
        settle(self.root)
        self.config = check_config(load(self.root / "zenith.json"))
        self.branch = self.config.get("branch", BRANCH)
        self.people, self.stock, self.sources = {}, {}, {}
        self.facts, self.threads, self.words, self.rules = {}, {}, [], []
        self.places, self.roads, self.events, self.says = {}, [], {}, {}
        self.origin = {}
        self._canon()
        self.journal = Journal(self.root / "journal.jsonl")
        self._cards = None
        self.folded = {}        # state.fold が、続きから積むために使う
        self.memo = {}          # 正本だけで決まる計算の控え

    def catch_up(self):
        """錠を待つ間に、ほかの窓で作品が進んでいたら、読み直す。"""
        if Journal(self.root / "journal.jsonl").tail != self.journal.tail:
            self.__init__(self.root)

    # --- 正本 --------------------------------------------------------------
    def files(self):
        folder = self.root / "canon"
        return sorted(p for p in folder.rglob("*.json") if not p.name.startswith(".")) if folder.is_dir() else []

    def _canon(self):
        for path in self.files():
            name = path.relative_to(self.root).as_posix()
            doc = load(path)
            require(isinstance(doc, dict), f"{name}：オブジェクトが要る")
            extra = doc.keys() - set(KINDS)
            require(not extra, f"{name}：知らない項目 {'、'.join(sorted(extra))}")
            for kind in ("people", "stock", "sources", "places"):
                require(isinstance(doc.get(kind, {}), dict), f"{name}：{kind} はオブジェクト")
                for key, row in doc.get(kind, {}).items():
                    ident(key, f"{name}：{kind}")
                    require(key not in getattr(self, kind), f"{name}：{kind}.{key} が別のファイルにもある（{self.origin.get((kind, key))}）")
                    getattr(self, kind)[key] = row
                    self.origin[kind, key] = name
            for kind in ("facts", "threads", "events", "says"):
                require(isinstance(doc.get(kind, []), list), f"{name}：{kind} は配列")
                for row in doc.get(kind, []):
                    require(isinstance(row, dict) and "id" in row, f"{name}：{kind} に id の無い行がある")
                    key = ident(row["id"], f"{name}：{kind}")
                    require(key not in getattr(self, kind), f"{name}：{kind}.{key} が2つある（{self.origin.get((kind, key))}）")
                    getattr(self, kind)[key] = row
                    self.origin[kind, key] = name
            for row in doc.get("words", []):
                shape(row, "w", "read same note open", f"{name}：words")
                text(row["w"], "w")
                strings(row.get("same", []), "same")
                self.words.append(row)
            self.rules += doc.get("rules", [])
            require(isinstance(doc.get("roads", []), list), f"{name}：roads は配列")
            self.roads += doc.get("roads", [])
        self._people()
        self._facts()
        self._threads()
        read_places(self)
        read_events(self)
        for key, row in self.stock.items():
            shape(row, "name count", "aka holder unit", f"stock.{key}")
            whole(row["count"], f"stock.{key}.count")
        for key, row in self.sources.items():
            shape(row, "kind origin locator", "license url note", f"sources.{key}")
            require(row["kind"] in LEVEL, f"sources.{key}：kind は {'・'.join(LEVEL)}")
        for row in self.rules:
            shape(row, "id say", "ban why from status since until places hard", "rules")
            strings(row.get("places", []), f"rules.{row['id']}.places")
            require(type(row.get("hard", False)) is bool, f"rules.{row['id']}.hard は true か false")
            for edge in ("since", "until"):
                if edge in row:
                    place(row[edge], f"rules.{row['id']}.{edge}")

    def _people(self):
        for who, p in self.people.items():
            at = f"people.{who}"
            shape(p, "name", "short read aka self calls voice want limit belief avoid look start dead role player first note age real", at)
            text(p["name"], at + ".name")
            whole(p.get("age", 0), at + ".age（年齢。数で書く）")
            require(type(p.get("real", False)) is bool, at + ".real：実在の人物なら true")
            for key in ("aka", "self", "avoid"):
                strings(p.get(key, []), f"{at}.{key}")
            calls = p.get("calls", {})
            require(isinstance(calls, dict) and calls.keys() <= self.people.keys(), f"{at}.calls：知らない相手がいる")
            require(isinstance(p.get("look", {}), dict) and isinstance(p.get("start", {}), dict), f"{at}：look と start はオブジェクト")
            if "dead" in p:
                place(p["dead"], at + ".dead")

    def _facts(self):
        for key, f in self.facts.items():
            at = f"facts.{key}"
            shape(f, "id text", "known reader secret about attr value key work layer branch from until sources wrong note", at)
            text(f["text"], at + ".text")
            known = f.get("known", ["*"])
            strings(known, at + ".known")
            require(known == ["*"] or set(known) <= self.people.keys(), f"{at}.known：知らない人物がいる")
            if "secret" in f:
                s = shape(f["secret"], "words", "read alias cover reveal", at + ".secret")
                for name in ("words", "read", "alias"):
                    strings(s.get(name, []), f"{at}.secret.{name}")
                require("known" in f, f"{at}：secret には known が要る（誰が知っているか）")
                if "reveal" in s:
                    place(s["reveal"], at + ".secret.reveal")
            for row in f.get("wrong", []):
                wrong(row, "who", {"reader", *self.people}, at + ".wrong")
                require(not set(row["who"]) & set(known) and known != ["*"], f"{at}.wrong：本当のことを知っている人（known）は、思い込めない")
            layer = f.get("layer", "own")
            require(layer in LAYER, f"{at}.layer：{'・'.join(LAYER)} のどれか")
            require((layer == "if") <= ("branch" in f), f"{at}：layer が if なら branch が要る")
            if "branch" in f:
                require(f["branch"] == BRANCH or f["branch"] in self.config.get("branches", {}), f"{at}.branch：branches に無い")
            if layer == "canon":
                require("work" in f and f["work"] in self.config.get("clocks", {}), f"{at}：原作の事実には work と、clocks の上限が要る")
                refs = strings(f.get("sources", []), at + ".sources")
                require(refs and set(refs) <= self.sources.keys(), f"{at}.sources：sources に無い出典がある")
            for edge in ("from", "until"):
                if edge in f:
                    point(f[edge], f"{at}.{edge}") if layer == "canon" else place(f[edge], f"{at}.{edge}")

    def _threads(self):
        for key, t in self.threads.items():
            at = f"threads.{key}"
            shape(t, "id kind text", "word due planted touched paid dropped fact note", at)
            require(t["kind"] in THREADS, f"{at}.kind：{'・'.join(THREADS)} のどれか")
            text(t["text"], at + ".text")
            for edge in ("due", "planted", "paid"):
                if edge in t:
                    place(t[edge], f"{at}.{edge}")
            for v in t.get("touched", []):
                place(v, at + ".touched")
            require("fact" not in t or t["fact"] in self.facts, f"{at}.fact：facts に無い")

    def canon_digest(self):
        return digest({p.relative_to(self.root).as_posix(): digest(read_text(p)) for p in self.files()})[:16]

    # --- 場面カード --------------------------------------------------------
    @property
    def cards(self):
        if self._cards is None:
            from .card import read_card
            cards = {}
            for path in sorted((self.root / "plan").glob("*.json")) if (self.root / "plan").is_dir() else []:
                card = read_card(self, load(path), path.name)
                require(card["id"] not in cards, f"plan/{path.name}：場面 {card['id']} が2つある")
                cards[card["id"]] = card
            self._cards = dict(sorted(cards.items(), key=lambda kv: (place(kv[1]["at"]), kv[0])))
        return self._cards

    def card(self, key):
        require(key in self.cards, f"場面 {key} のカードが無い（plan/{key}.json）")
        return self.cards[key]

    def rules_at(self, card=None):
        """この場面で効いている決まり。since・until の間だけ、places の場所だけの物もある。"""
        return [r for r in self.rules if r.get("status", "on") == "on" and (card is None or (
            ("since" not in r or place(r["since"]) <= place(card["at"])) and ("until" not in r or place(card["at"]) <= upto(r["until"]))
            and (not r.get("places") or any(p in card.get("place", "") for p in r["places"]))))]

    # --- 分岐 --------------------------------------------------------------
    def lineage(self, branch=None):
        """分岐をさかのぼり、それぞれをどの位置まで引き継ぐかを返す。"""
        now, limit, out = branch or self.branch, None, {}
        branches = self.config.get("branches", {})
        require(now == BRANCH or now in branches, f"分岐 {now} が無い")
        while True:
            out[now] = limit
            if now not in branches:
                return out
            fork = place(branches[now]["at"])
            limit = fork if limit is None else min(limit, fork)
            now = branches[now]["from"]

    def name(self, who):
        p = self.people[who]
        return p.get("short") or p["name"]

    def names(self, who):
        """本文でその人を指しうる語。長いものから。"""
        p = self.people[who]
        return sorted({p["name"], p.get("short") or p["name"], *p.get("aka", [])}, key=len, reverse=True)
