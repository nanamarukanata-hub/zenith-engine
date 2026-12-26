"""台本を実行できる形に直し、行ける状態を全部たどる。

同じ仕組みを、分岐の検査・書き出しの照合・試遊が使う。だから、検査した道と、遊んだ道がずれない。
"""
from collections import deque
from heapq import heappop, heappush

from . import expr
from .zs import SHOWN, everything, visible

CAP = 40000


def compile_(script):
    """節を、番地つきの命令の列にする。"""
    code, entry = [], {}
    start = {}

    def add(op, node, **kw):
        code.append(dict(op=op, node=node, **kw))
        return len(code) - 1

    def body(rows, node):
        for row in rows:
            kind = row["k"]
            if kind == "when":
                leave = []
                for arm in row["arms"]:
                    test = add("test", node, cond=arm["if"], other=None, row=row) if "if" in arm else None
                    body(arm["rows"], node)
                    leave.append(add("goto", node, to=None))
                    if test is not None:
                        code[test]["other"] = len(code)
                for n in leave:
                    code[n]["to"] = len(code)
            elif kind == "pick":
                here, leave = add("pick", node, row=row, options=[]), []
                for o in row["options"]:
                    code[here]["options"].append(dict(row=o, cond=o.get("if"), to=len(code)))
                    body(o["rows"], node)
                    leave.append(add("goto", node, to=None))
                for n in leave:
                    code[n]["to"] = len(code)
            elif kind != "note":
                add(kind, node, row=row)

    for node in script["nodes"]:
        entry[node["id"]] = len(code)
        body(node["rows"], node["id"])
        add("open", node["id"])
    # 場面の ID でも、その最初の節へ行ける。
    start.update({k: entry[v] for k, v in script.get("alias", {}).items() if k not in entry})
    return code, {**entry, **start}


def kinds(script):
    """変数の型。数と印の両方に使われていれば、食い違いとして返す。"""
    number, flag = set(), set()
    for name, value in script["vars"].items():
        (flag if isinstance(value, bool) else number).add(name)

    def look(e):
        if e and e[0] == "cmp":
            number.add(e[1])
        elif e and e[0] == "var":
            flag.add(e[1])
        elif e and e[0] != "const":
            for x in e[1:]:
                look(x)

    for _, row in everything(script):
        look(row.get("if"))
        for arm in row.get("arms", []):
            look(arm.get("if"))
        if row["k"] == "set":
            (flag if isinstance(row["value"], bool) else number).add(row["name"])
    return number, flag


def first(script):
    number, flag = kinds(script)
    return {**{n: 0 for n in number}, **{n: False for n in flag - number}, **script["vars"]}


def apply(row, env):
    name, value = row["name"], row["value"]
    return {**env, name: value if row["op"] == "=" else int(env.get(name, 0)) + (value if row["op"] == "+=" else -value)}


class Tour:
    """行ける状態を、近い順に全部たどった結果。"""

    def __init__(self, script, watch=None, marks=None, cap=CAP):
        """marks は 番地 → 通ったと覚えておく札。(前提の札, 札) と組で渡すと、前提の札を持って通った時だけ覚える。watch は 番地 → [(名, 条件(変数, 札))]。条件が真になる最初の状態を hits に残す。

        番地は命令の番号か、選択肢なら (命令の番号, 何番目)。道の終わりは "last"。
        """
        self.script, (self.code, self.entry) = script, compile_(script)
        self.start = script.get("start") or script["nodes"][0]["id"]
        self.watch, self.marks, self.cap = watch or {}, marks or {}, cap
        used = {n for _, row in everything(script) for e in [row.get("if"), *(a.get("if") for a in row.get("arms", []))] for n in expr.names(e)}
        begin = first(script)
        self.names = sorted(used)
        self._limits()
        self.hits, self.offered, self.passed, self.ends, self.exits, self.opened, self.shut = {}, set(), set(), {}, {}, {}, {}
        self.came, self.next, self.size, self.done, self.whole = {}, {}, {}, set(), True
        if self.start in self.entry:
            self._go((self.entry[self.start], self._pack({n: begin.get(n, 0) for n in self.names}, frozenset())))

    def _limits(self):
        """増える一方の数は、比べている数を超えた所で止めて数える。同じ結果のまま、状態が有限になる。"""
        marks, up, down = {}, set(), set()
        for _, row in everything(self.script):
            for e in [row.get("if"), *(a.get("if") for a in row.get("arms", []))]:
                for name, n in expr.bounds(e):
                    marks.setdefault(name, []).append(n)
            if row["k"] == "set" and row["op"] != "=":
                grows = (row["value"] > 0) == (row["op"] == "+=")
                (up if grows else down).add(row["name"])
        self.top = {n: max(v) + 1 for n, v in marks.items() if n not in down}
        self.low = {n: min(v) - 1 for n, v in marks.items() if n not in up}

    def _pack(self, env, told):
        values = []
        for n in self.names:
            v = env[n]
            if not isinstance(v, bool):
                v = min(v, self.top.get(n, v))
                v = max(v, self.low.get(n, v))
            values.append(v)
        return tuple(values), told

    def _go(self, begin):
        self.came[begin], queue = None, deque([begin])
        while queue:
            state = queue.popleft()
            for label, target in self._run(state):
                self.next[state].append(target)
                if target not in self.came:
                    if len(self.came) >= self.cap:
                        self.whole = False
                        continue
                    self.came[target] = (state, label)
                    queue.append(target)

    def _run(self, state):
        """次の分かれ道まで、まっすぐ進む。"""
        pc, (values, told) = state
        env, told = dict(zip(self.names, values)), set(told)
        self.next[state], self.size[state] = [], 0
        while True:
            step = self.code[pc]
            op, row = step["op"], step.get("row")
            self._look(pc, state, env, told)
            told = self._mark(pc, told)
            self.passed.add(pc)
            if op in SHOWN:
                self.size[state] += visible(row["text"])
            if op == "set" and row["name"] in env:
                env = apply(row, env)
            if op == "test" and not expr.holds(step["cond"], env):
                pc = step["other"]
                continue
            if op == "goto":
                pc = step["to"]
                continue
            if op in ("end", "open"):
                (self.ends.setdefault(row["name"], state) if op == "end" else self.opened.setdefault(step["node"], state))
                self._look("last", state, env, told)
                self.done.add(state)
                return []
            if op == "jump":
                if row["to"] not in self.entry:
                    self.exits.setdefault(row["to"], state)
                    self._look("last", state, env, told)
                    self.done.add(state)
                    return []
                return [(row["to"], (self.entry[row["to"]], self._pack(env, frozenset(told))))]
            if op == "pick":
                ways = []
                for n, o in enumerate(step["options"]):
                    if expr.holds(o["cond"], env):
                        self.offered.add((pc, n))
                        self._look((pc, n), state, env, told)
                        ways.append((f"「{o['row']['text']}」", (o["to"], self._pack(env, frozenset(self._mark((pc, n), told))))))
                if not ways:
                    self.shut.setdefault(pc, state)
                return ways
            pc += 1

    def _mark(self, where, told):
        tags = self.marks.get(where)
        if not tags:
            return told
        told = told | {t for t in tags if isinstance(t, str)}
        return told | {t[1] for t in tags if not isinstance(t, str) and t[0] in told}

    def _look(self, where, state, env, told):
        for name, test in self.watch.get(where, ()):
            if name not in self.hits and test(env, told):
                self.hits[name] = state

    def trapped(self):
        """どの結末にも出られない状態のうち、一番近いもの。"""
        back, good = {}, [s for s, out in self.next.items() if not out]
        for s, out in self.next.items():
            for t in out:
                back.setdefault(t, []).append(s)
        seen = set(good)
        while good:
            for s in back.get(good.pop(), ()):
                if s not in seen:
                    seen.add(s)
                    good.append(s)
        return next((s for s in self.came if s not in seen), None)

    def route(self, state):
        path = []
        while self.came[state]:
            state, label = self.came[state]
            path.append(label)
        return " → ".join([self.start, *reversed(path)])

    def lengths(self):
        """1周の字数。一番短い道と、輪が無ければ一番長い道。"""
        finals = self.done
        if not finals or not self.whole:
            return dict(short=None, long=None)
        begin = next(iter(self.came))
        best, heap, short = {begin: self.size[begin]}, [(self.size[begin], 0, begin)], None
        count = 0
        while heap:
            n, _, s = heappop(heap)
            if n > best.get(s, n):
                continue
            if s in finals:
                short = n
                break
            for t in self.next[s]:
                if n + self.size[t] < best.get(t, 1 << 60):
                    best[t] = n + self.size[t]
                    count += 1
                    heappush(heap, (best[t], count, t))
        waiting, order = {s: 0 for s in self.next}, []
        for out in self.next.values():
            for t in out:
                waiting[t] += 1
        ready, long = [s for s, n in waiting.items() if not n], {begin: self.size[begin]}
        while ready:
            s = ready.pop()
            order.append(s)
            for t in self.next[s]:
                long[t] = max(long.get(t, 0), long[s] + self.size[t])
                waiting[t] -= 1
                if not waiting[t]:
                    ready.append(t)
        return dict(short=short, long=max(long[s] for s in finals) if len(order) == len(self.next) else None)


class Player:
    """1周分を進める。書き出した先の動きと突き合わせる時に使う。"""

    def __init__(self, script):
        self.script, (self.code, self.entry) = script, compile_(script)
        self.env, self.pc = first(script), self.entry[script.get("start") or script["nodes"][0]["id"]]

    def go(self, limit=100000):
        """次の選択肢か結末まで。[(話者, 文)] と、選べる [(番号, 文)] を返す。"""
        shown = []
        for _ in range(limit):
            step = self.code[self.pc]
            op, row = step["op"], step.get("row")
            if op in SHOWN:
                shown.append((row.get("who", ""), row["text"]))
            elif op == "set":
                self.env = apply(row, self.env)
            elif op == "test" and not expr.holds(step["cond"], self.env):
                self.pc = step["other"]
                continue
            elif op == "goto":
                self.pc = step["to"]
                continue
            elif op == "jump":
                if row["to"] not in self.entry:
                    return shown, []
                self.pc = self.entry[row["to"]]
                continue
            elif op in ("end", "open"):
                return shown, []
            elif op == "pick":
                self.ways = [(o["row"]["text"], o["to"]) for o in step["options"] if expr.holds(o["cond"], self.env)]
                return shown, [t for t, _ in self.ways]
            self.pc += 1
        return shown, []

    def choose(self, n):
        self.pc = self.ways[n][1]


def transcripts(script, limit=2000, depth=60):
    """選び方の列 → 出た文と選択肢。書き出し前後の台本が同じかを比べるための、全部の道。"""
    out, queue = {}, [()]
    while queue and len(out) < limit:
        path = queue.pop()
        p = Player(script)
        shown, ways = p.go()
        for n in path:
            p.choose(n)
            shown, ways = p.go()
        out[path] = (shown, ways)
        if len(path) < depth:
            queue += [(*path, n) for n in reversed(range(len(ways)))]
    return out


def nodes_reached(tour):
    return {tour.code[pc]["node"] for pc in tour.passed}


__all__ = ["Tour", "Player", "compile_", "first", "kinds", "transcripts", "nodes_reached"]
