"""1場面から見える世界。誰が何を知り、本文に何を出してはいけないか。"""
from collections import Counter, defaultdict

from ..base import norm, require
from .state import fold
from .timeline import ended, place, point, reached, tick, upto
from .work import LAYER, LEVEL


def evidence(work, fact):
    """原作の事実は、公式を含む別系統2つで裏づける。strict が false なら1つでよい。"""
    refs = [r for r in fact.get("sources", []) if work.sources[r]["kind"] in ("archive", "official")]
    if not refs or not work.config.get("strict", True):
        return refs
    enough = (len({norm(work.sources[r]["origin"]) for r in refs}) >= 2
              and len({norm(work.sources[r]["locator"]) for r in refs}) >= 2
              and any(work.sources[r]["kind"] == "official" for r in refs))
    return refs if enough else []


def settle(work, key, f):
    """場面の位置によらない部分。(事実, 分岐, 始まり, 終わり, 使えない理由, 枠, (格, 事実, 行))"""
    layer, start, end, refused = f.get("layer", "own"), (0, 0), (10**9, 10**9), None
    if layer == "canon":
        now = tick(work.config.get("clocks", {})[f["work"]])[0]
        refs = evidence(work, f)
        if not reached(point(f.get("from")), now) or ended(point(f.get("until")), now):
            refused = "out_of_time"
        elif not refs:
            refused = "no_evidence"
    else:
        start, end, refs = place(f.get("from", 0)), upto(f.get("until", 10**8)), f.get("sources", [])
    rank = (LAYER[layer], max((LEVEL[work.sources[r]["kind"]] for r in refs if r in work.sources), default=0))
    return key, f.get("branch"), start, end, refused, f"{f.get('work', 'own')}/{f['key']}" if "key" in f else "id/" + key, (rank, key, f)


def resolve(work, at, branch=None):
    """時点・分岐・出典の格で、いま有効な事実を1枠に1つ選ぶ。視点で絞るのは、選んだ後。"""
    if "facts" not in work.memo:
        work.memo["facts"] = [settle(work, key, f) for key, f in work.facts.items()]
    lineage, groups, dropped, conflicts = work.lineage(branch), defaultdict(list), {}, []
    for key, home, start, end, refused, slot, row in work.memo["facts"]:
        if home is not None and home not in lineage:
            dropped[key] = "other_branch"
        elif not start <= at <= end:
            dropped[key] = "out_of_time"
        elif refused:
            dropped[key] = refused
        else:
            groups[slot].append(row)
    active = {}
    for slot, group in groups.items():
        if len(group) == 1:
            active[group[0][1]] = [group[0][1]]
            continue
        top = max(g[0] for g in group)
        best = [g for g in group if g[0] == top]
        for g in group:
            if g[0] != top:
                dropped[g[1]] = "overridden"
        if len({norm(g[2]["text"]) for g in best}) > 1:
            conflicts.append(slot)
            dropped.update({g[1]: "conflict" for g in best})
            continue
        active[best[0][1]] = [g[1] for g in best]
        dropped.update({g[1]: "same" for g in best[1:]})
    return active, dropped, sorted(conflicts)


class View:
    """場面カードの時点で組み立てた、執筆・検査・情報差の共通の土台。"""

    def __init__(self, work, card, extra=()):
        self.work, self.card = work, card
        self.at = place(card["at"])
        self.branch = card.get("branch", work.branch)
        self.pov, self.cast = card["pov"], card["cast"]
        self.state = fold(work, self.at, card.get("time"), self.branch, extra)
        self.active, self.dropped, self.conflicts = resolve(work, self.at, self.branch)
        self.known = {key: set() for key in self.active}
        single = {key for key, same in self.active.items() if len(same) == 1}
        for who, knows in self.state.knows.items():
            for key in single.intersection(knows):
                self.known[key].add(who)
            for key in self.active.keys() - single:
                # 同じ内容の行が複数ある時は、狭いほうの公開範囲に合わせる。
                if all(k in knows for k in self.active[key]):
                    self.known[key].add(who)
        self.reveals = {r["fact"]: r for r in card.get("reveal", [])}
        for key in self.reveals:
            require(key in self.active, f"{card['id']}：明かす事実 {key} は、この時点では有効ではない（{self.dropped.get(key)}）")
        self.misled = {r["fact"]: r for r in card.get("mislead", [])}
        self.false = self._false()
        self.secrets = {key: self._secret(key) for key, f in work.facts.items() if "secret" in f and self.dropped.get(key) != "same"}
        self._simulate()

    def _false(self):
        """思い込ませる設計の食い違い。嘘は、本当のことを知っている人にしかつけず、知っている人には効かない。"""
        out = []
        for key, r in self.misled.items():
            if key not in self.active:
                continue
            if r["kind"] == "lie" and r["by"] not in self.known[key]:
                out.append(dict(rule="lie_unaware", detail=f"{key}：{self.work.name(r['by'])}は、本当のことを知らない"))
            aware = [w for w in r["to"] if (key in self.state.reader if w == "reader" else w in self.known[key])]
            if aware:
                out.append(dict(rule="belief_known", detail=f"{key}：{'・'.join('読者' if w == 'reader' else self.work.name(w) for w in aware)}は、もう本当のことを知っている"))
        return out

    def believes(self, who, key):
        """その人が、この場面で信じている間違い。嘘をついている本人も、口ではそう言う。→ その言い分か None"""
        row, held = self.misled.get(key), self.state.beliefs.get(who, {}).get(key)
        if row and (who in row["to"] or who == row.get("by")):
            return row["as"]
        return None if self.aware(who, key) and not held else held and held["as"]

    def _secret(self, key):
        if key not in self.active:
            # 古い説や別の分岐の秘密も、本文に出れば漏れになる。
            return "hidden"
        reader, pov = key in self.state.reader, self.pov in self.known[key]
        if key in self.reveals and "reader" in self.reveals[key]["to"]:
            return "revealed"
        if reader and (pov or self.pov in self.reveals.get(key, {}).get("to", [])):
            return "open"
        return "reader_only" if reader else "held" if pov else "hidden"

    def _simulate(self):
        """行動の順に、知識と残量を進める。"""
        card, work = self.card, self.work
        knows = {w: {k for k, who in self.known.items() if w in who} for w in self.cast}
        stock, self.stock_before = dict(self.state.stock), dict(self.state.stock)
        self.problems = []
        for b in card["beats"]:
            for need in b.get("needs", []):
                if need not in self.active:
                    self.problems.append(dict(rule="need_inactive", at=b["id"], detail=f"{need}：{self.dropped.get(need)}"))
                elif need not in knows[b["who"]]:
                    self.problems.append(dict(rule="actor_unaware", at=b["id"], detail=f"{work.name(b['who'])}は {need} を知らない"))
            for item, n in b.get("spend", {}).items():
                stock[item] -= n
                if stock[item] < 0:
                    self.problems.append(dict(rule="stock_over", at=b["id"], detail=f"{work.stock[item]['name']}が {-stock[item]} 足りない"))
            for item, n in b.get("gain", {}).items():
                stock[item] += n
            for r in self.reveals.values():
                if r.get("beat") == b["id"]:
                    for who in r["to"]:
                        if who in knows:
                            knows[who].add(r["fact"])
        for r in self.reveals.values():
            for who in r["to"]:
                if who in knows:
                    knows[who].add(r["fact"])
        self.stock_after, self.after = stock, knows
        for key in card.get("use", []):
            if key not in self.active:
                self.problems.append(dict(rule="use_inactive", at="use", detail=f"{key}：{self.dropped.get(key)}"))
            elif self.pov not in self.known[key] and self.pov not in self.reveals.get(key, {}).get("to", []):
                self.problems.append(dict(rule="use_unknown", at="use", detail=f"視点人物は {key} を知らない"))
        for who in self.cast:
            if self.state.slots.get(who + ".dead", {}).get("value"):
                self.problems.append(dict(rule="dead_cast", at="cast", detail=f"{work.name(who)}は、この時点で死んでいる"))

    # --- 視点に許されたもの --------------------------------------------------
    def allowed(self):
        """視点人物が使ってよい事実。伏せたまま持つものは別に返す。"""
        free, held = [], []
        for key in self.active:
            if self.pov not in self.known[key]:
                continue
            (held if self.secrets.get(key) == "held" else free).append(key)
        return free, held

    def barred(self, *kinds):
        """本文に出してはいけない秘密。"""
        kinds = kinds or ("hidden", "held", "reader_only")
        return [k for k, v in self.secrets.items() if v in kinds]

    def aware(self, who, key):
        """この場面が終わるまでに、その人がその事実を知りうるか。"""
        return key in self.after.get(who, ()) or who in self.known.get(key, ())

    def summary(self):
        return dict(scene=self.card["id"], at=list(self.at), branch=self.branch, problems=self.problems,
                    conflicts=self.conflicts, dropped=dict(Counter(self.dropped.values())),
                    secrets={k: v for k, v in self.secrets.items()},
                    stock={self.work.stock[k]["name"]: [self.stock_before[k], v] for k, v in self.stock_after.items()})
