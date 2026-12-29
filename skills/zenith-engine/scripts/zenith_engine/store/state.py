"""出来事を積み上げて、ある位置での状態を出す。

人物の知識と世界の状態は、物語の中の時刻で積む。読者の知識は、読む順で積む。
回想の場面を後から読ませても、人物が昔から知っていたことと、読者がいま知ったことが混ざらない。
"""
from dataclasses import dataclass, field, replace

from ..base import require
from .timeline import moment, place, tag


@dataclass
class State:
    at: tuple
    time: tuple = None
    slots: dict = field(default_factory=dict)       # 枠 → {"value","at","by"}
    stock: dict = field(default_factory=dict)       # 物 → 個数
    knows: dict = field(default_factory=dict)       # 人物 → {事実: {"at","how"}}
    reader: dict = field(default_factory=dict)      # 事実 → {"at","how"}
    beliefs: dict = field(default_factory=dict)     # 人物か reader → {事実: {"as","kind","from","at","by"}}。本当のことを知るまで続く思い込み
    threads: dict = field(default_factory=dict)     # 伏線 → {"planted","touched","paid","dropped"}
    used: dict = field(default_factory=dict)        # 事実 → 最後に使った位置
    issues: list = field(default_factory=list)
    unread: list = field(default_factory=list)      # 読む順で見つかった食い違い。issues の後ろに付ける
    scenes: list = field(default_factory=list)

    def of(self, who):
        return {k.split(".", 1)[1]: v["value"] for k, v in self.slots.items() if k.startswith(who + ".")}


def believe(state, who, fact, row, where, by):
    state.beliefs.setdefault(who, {})[fact] = {"as": row["as"], "kind": row["kind"], "from": row.get("by") if where is None else row.get("from"), "at": where, "by": by}


def timed(rows, extra=()):
    """時刻の書かれていない場面は、読む順で直前の場面の時刻を引き継ぐ。"""
    out, carry, scale = [], None, None
    for row in sorted([*rows, *extra], key=lambda r: (place(r["at"]), r.get("n", 10**9))):
        t = moment(row.get("time")) or carry
        if t:
            require(scale in (None, t[0]), f"{row['id']}：time の書き方が2種類混ざっている（日数と日付）")
            scale = t[0]
        carry = t
        out.append((place(row["at"]), t, row))
    return out


def fold(work, at=None, time=None, branch=None, extra=()):
    """位置 at の直前の状態。at を省くと、確定済みの全部を積んだ状態。

    場面を順に見ていく時は、前の場面までの積み上げの続きから始める。間に回想が挟まり、続きにならなければ、初めから積む。
    """
    lineage = work.lineage(branch)
    live = work.journal.live(lineage)
    rows = timed(live, extra) if extra else work.journal.remember("timed", lineage, lambda: timed(live))
    at = place(at) if at is not None else (10**9, 0)
    read = [r for r in rows if r[0] < at]
    now = moment(time) or (read[-1][1] if read else None)

    def lived(row):
        where, when, _ = row
        if now and when and now[0] == when[0]:
            return when[1] < now[1] or (when[1] == now[1] and where < at)
        return where < at

    past = sorted(filter(lived, rows), key=lambda r: (r[1] or ("", 0), r[0]))
    dead = [w for w, p in work.people.items() if "dead" in p and place(p["dead"]) <= at]
    old, old_dead, old_past, old_read = work.folded.get(branch) or (None, None, (), ())
    if old is None or dead != old_dead or old_past != past[:len(old_past)] or old_read != read[:len(old_read)]:
        old, old_past, old_read = first(work, dead), (), ()
    state = copy(old)
    live_through(work, state, past[len(old_past):])
    read_through(work, state, read[len(old_read):])
    work.folded[branch] = state, dead, past, read
    out = copy(state)
    out.at, out.time = at, now
    out.issues += out.unread
    return out


def copy(state):
    """中身の行は書き換えないので、入れ物だけを写す。伏線だけは、行を書き足していく。"""
    return replace(state, slots=dict(state.slots), stock=dict(state.stock), knows={k: dict(v) for k, v in state.knows.items()},
                   reader=dict(state.reader), beliefs={k: dict(v) for k, v in state.beliefs.items()},
                   threads={k: {**t, "touched": list(t["touched"])} for k, t in state.threads.items()},
                   used=dict(state.used), issues=list(state.issues), unread=list(state.unread), scenes=list(state.scenes))


def first(work, dead):
    """何も起きていない時の状態。"""
    state = State(None)
    for who, p in work.people.items():
        state.knows[who] = {}
        for key, value in p.get("start", {}).items():
            state.slots[f"{who}.{key}"] = dict(value=value, at=None, by="start")
        if who in dead:
            state.slots[f"{who}.dead"] = dict(value=True, at=place(p["dead"]), by="people")
    for key, row in work.stock.items():
        state.stock[key] = row["count"]
    for key, f in work.facts.items():
        known = f.get("known", ["*"])
        for who in work.people if known == ["*"] else known:
            state.knows[who][key] = dict(at=None, how="はじめから")
        for row in f.get("wrong", []):
            for who in row["who"]:
                believe(state, who, key, row, None, "はじめから")
        if f.get("reader", "secret" not in f and known == ["*"]):
            state.reader[key] = dict(at=None, how="はじめから")
    for key, t in work.threads.items():
        state.threads[key] = dict(planted=place(t["planted"]) if "planted" in t else None,
                                  touched=sorted(place(v) for v in t.get("touched", [])),
                                  paid=place(t["paid"]) if "paid" in t else None, dropped=t.get("dropped"))
    return state


def note(issues, rule, row, detail):
    issues.append(dict(rule=rule, scene=row["id"], at=list(place(row["at"])), detail=detail))


def live_through(work, state, rows):
    """人物と世界に起きたことを、物語の時刻の順に積む。"""
    for where, _, row in rows:
        for c in row.get("changes", []):
            if "set" in c:
                old = state.slots.get(c["set"], {}).get("value")
                if "was" in c and c["was"] != old:
                    note(state.issues, "state_conflict", row, f"{c['set']}：前は {old!r} のはずが、{c['was']!r} とある")
                state.slots[c["set"]] = dict(value=c["to"], at=where, by=row["id"])
            elif "stock" in c:
                if c["stock"] not in state.stock:
                    note(state.issues, "unknown_item", row, c["stock"])
                    continue
                state.stock[c["stock"]] += c["by"]
                if state.stock[c["stock"]] < 0:
                    note(state.issues, "stock_over", row, f"{work.stock[c['stock']]['name']}が {-state.stock[c['stock']]} 足りない")
            elif "know" in c:
                if c["know"] not in work.facts:
                    note(state.issues, "unknown_fact", row, c["know"])
                    continue
                for who in c["who"]:
                    if who != "reader" and who in state.knows:
                        state.knows[who].setdefault(c["know"], dict(at=where, how=c.get("how", row["id"])))
                        state.beliefs.get(who, {}).pop(c["know"], None)
            elif "believe" in c and c["believe"] in work.facts:
                for who in c["who"]:
                    if who in state.knows and c["believe"] not in state.knows[who]:
                        believe(state, who, c["believe"], c, where, row["id"])
            elif "use" in c:
                for key in c["use"]:
                    state.used[key] = where


def read_through(work, state, rows):
    """読者に見せたことを、読む順に積む。"""
    for where, _, row in rows:
        if row["op"] in ("accept", "import") and row.get("draft"):
            state.scenes.append(row["id"])
        for c in row.get("changes", []):
            if "know" in c and "reader" in c["who"] and c["know"] in work.facts:
                state.reader.setdefault(c["know"], dict(at=where, how=c.get("how", row["id"])))
                state.beliefs.get("reader", {}).pop(c["know"], None)
            elif "believe" in c and "reader" in c["who"] and c["believe"] in work.facts and c["believe"] not in state.reader:
                believe(state, "reader", c["believe"], c, where, row["id"])
            elif "use" in c:
                # 場面で使われた、秘密ではない事実は、読者もそこで知る。
                for key in c["use"]:
                    if "secret" not in work.facts.get(key, {"secret": 1}):
                        state.reader.setdefault(key, dict(at=where, how=row["id"]))
                        state.beliefs.get("reader", {}).pop(key, None)
            elif "thread" in c:
                t = state.threads.get(c["thread"])
                if t is None:
                    note(state.unread, "unknown_thread", row, c["thread"])
                elif c["act"] == "plant" and t["planted"] is None:
                    t["planted"] = where
                elif c["act"] in ("plant", "touch"):
                    t["touched"].append(where)
                elif c["act"] == "pay":
                    if t["planted"] is None:
                        note(state.unread, "paid_before_planted", row, f"{c['thread']} は、まだ置かれていない（{tag(where)}）")
                    t["paid"] = where
                elif c["act"] == "drop":
                    t["dropped"] = row["id"]
