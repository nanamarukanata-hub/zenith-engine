"""ほかの形の台本を読む。Yarn・ink・Twee・Ren'Py・TyranoScript の基本の書き方。

読めない行は捨てない。覚え書きとして台本の同じ場所へ残し、行番号つきで知らせる。
"""
from html import unescape as plain
import json
import re

from ..base import ZenithError, require
from . import expr
from .zs import SAY, WHO, _row, _tail, everything, leaves, parse, stamp, unescape, voiced, write

ENDING = "終わり"


# --- 共通 ---------------------------------------------------------------------
def mask(raw):
    """\\ で逃がした字を、記号として読まれない字へ替えておく。unmask で戻す。"""
    return re.sub(r"\\([\x21-\uffff])", lambda m: chr(0xF0000 + ord(m[1])), raw)


def unmask(raw):
    return re.sub("[\U000F0000-\U000FFFFD]", lambda m: chr(ord(m[0]) - 0xF0000), raw)


class Source:
    def __init__(self, raw):
        self.raw, self.lines = raw.split("\n"), mask(raw).split("\n")
        self.left, self.seen = [], {}

    def miss(self, n, why):
        self.left.append(f"{n + 1}行：{why}　{self.raw[n].strip()[:60]}")

    def lost(self, n, why):
        """読めない行を、覚え書きにして残す。"""
        self.miss(n, why)
        return dict(k="note", text=f"未変換（{n + 1}行）：{self.raw[n].strip()}")

    def cond(self, raw, n):
        def visited(m):
            return self.seen.setdefault(m[1], "seen_" + ident(m[1]).replace(".", "_").replace("-", "_"))

        try:
            return expr.parse(re.sub(r"visited(?:_count)?\(\s*[\"']([^\"']+)[\"']\s*\)", visited, unmask(raw)))
        except ZenithError:
            self.miss(n, "条件が読めないので、名だけの印に置き換えた")
            return ["var", f"unread_{n + 1}"]

    def ours(self, n):
        """自分で書き出した覚え書きなら、元の要素へ戻す。"""
        note = self.raw[n].split("//", 1)[1].strip()
        if note.startswith("@stage "):
            return dict(k="stage", text=note[7:])
        return _row(note[4:]) if note.startswith("@zs ") else dict(k="note", text=note)


def ident(raw):
    out = re.sub(r"[^A-Za-z0-9_.-]", "_", raw.strip())[:60]
    return out if re.match(r"[A-Za-z0-9_]", out) else "n" + out


def table(names):
    """節の名 → 記法の ID。英数字で書けない名には、出てくる順の番号を付ける。"""
    out, used = {}, set()
    for raw in names:
        base = ident(raw) if re.fullmatch(r"[\x20-\x7e]+", raw) and re.search(r"[A-Za-z0-9]", raw) else f"n{len(out) + 1}"
        key, k = base, 2
        while key in used:
            key, k = f"{base}_{k}", k + 1
        used.add(key)
        out[raw] = key
    return out


def assign(raw):
    """「x = 1」「$x to $x + 1」「x += 1」「x++」を1つの形に。変わらない代入は {}、読めなければ None。"""
    raw = unmask(raw).strip().rstrip(";").strip()
    m = re.fullmatch(rf"\$?({expr.NAME})\s*(\+\+|--)", raw)
    if m:
        return dict(k="set", name=m[1], op=m[2][0] + "=", value=1)
    m = re.fullmatch(rf"\$?({expr.NAME})\s*(\+=|-=|=|\bto\b)\s*(.+)", raw)
    if not m:
        return None
    name, op, value = m[1], m[2].replace("to", "="), m[3].strip()
    if op == "=" and value in (name, "$" + name):
        return {}
    turn = re.fullmatch(rf"\$?{name}\s*([+-])\s*(\d+)", value)
    if turn and op == "=":
        return dict(k="set", name=name, op=turn[1] + "=", value=int(turn[2]))
    if value.lower() in ("true", "false") and op == "=":
        return dict(k="set", name=name, op="=", value=value.lower() == "true")
    return dict(k="set", name=name, op=op, value=int(value)) if re.fullmatch(r"-?\d+", value) else None


def person(raw):
    """話者の名を、記法で書ける字だけにする。"""
    raw = unmask(raw).strip()
    if raw and not raw.strip("?？"):
        return "？？？"
    return raw if re.fullmatch(WHO, raw) else re.sub(r"[\s「」『』（）()\[\]［］{}#?？=~+\-/\\、。,.!！:：]+", "_", raw).strip("_")[:24] or "話者"


def spoken(raw, colon, tags=()):
    """1行の文。「名：」か「名「」」の形なら台詞にする。colon は、話者の印と見る字。"""
    key, notes, plain = None, {}, False
    for tag in tags:
        name, _, value = unmask(tag).strip().partition(":")
        if name in ("line", "id") and value.strip():
            key = ident(value)
        elif name == "tell" and not value:
            plain = True
        elif name:
            notes[re.sub(r"[\s\[\]［］:：]", "_", name)[:12]] = re.sub(r"[\[\]［］]", "", value.strip()) or "あり"
    raw = raw.strip()
    m = None if plain else re.match(rf"([^{colon}「」。、{{}}]{{1,40}}?)\s*[{colon}]\s*(?=\S)", raw)
    if m:
        row = dict(k="say", who=person(m[1]), text=unmask(raw[m.end():]))
    elif not plain and (m := SAY.fullmatch(unmask(raw))):
        row = dict(k="say", who=m[1], text=m[3])
        notes = {**({"声": m[2].strip()} if m[2] else {}), **notes}
    else:
        row = dict(k="tell", text=unmask(raw))
    return {**row, **({"notes": notes} if notes else {}), **({"id": key} if key else {})}


def inner(rows):
    """入れ子の並びを、内側から順に。"""
    for r in rows:
        for box in r.get("options", []) + r.get("arms", []):
            yield from inner(box["rows"])
            yield box["rows"]


def rename(e, names):
    if e[0] in ("var", "cmp"):
        return [e[0], names.get(e[1], e[1]), *e[2:]]
    return e if e[0] == "const" else [e[0], *(rename(x, names) for x in e[1:])]


def conditions(script):
    for _, r in everything(script):
        for box in [r, *r.get("arms", [])]:
            if "if" in box:
                yield box


def split(nodes, src):
    """行き先になる名（mark）の所で、節を分ける。"""
    wanted = {r["to"] for _, r in everything(dict(nodes=nodes)) if r["k"] == "jump"}
    out = []

    def cut(rows):
        for i, r in enumerate(rows):
            if r["k"] == "mark" and r["name"] in wanted:
                if not leaves(rows[i + 1:]):
                    src.miss(r["n"], "入れ子の中の名へは飛べない。行き先を節に分ける")
                    continue
                out.append(dict(id=r["name"], rows=[r, *rows[i + 1:]]))
                rows[i:] = [dict(k="jump", to=r["name"])]
                return

    for node in nodes:
        for rows in inner(node["rows"]):
            cut(rows)
        part = dict(node, rows=[])
        out.append(part)
        for r in node["rows"]:
            if r["k"] == "mark" and r["name"] in wanted:
                if not leaves(part["rows"]):
                    part["rows"].append(dict(k="jump", to=r["name"]))
                part = dict(id=r["name"], rows=[])
                out.append(part)
            part["rows"].append(r)
    first = nodes[0]["id"] if nodes else None
    return sorted(out, key=lambda n: n["id"] != first)


def once(script):
    """一度きりの選択肢。戻って来られる節では、印を立てて同じ動きにする。"""
    goes = {n["id"]: {r["to"] for _, r in everything(dict(nodes=[n])) if r["k"] == "jump"} for n in script["nodes"]}
    count = 0
    for node in script["nodes"]:
        met, queue = set(), list(goes[node["id"]])
        while queue:
            k = queue.pop()
            if k not in met:
                met.add(k)
                queue += goes.get(k, ())
        for _, r in list(everything(dict(nodes=[node]))):
            if r.pop("once", None) and node["id"] in met:
                count += 1
                r["if"] = expr.both(r.get("if"), ["not", ["var", f"once_{count}"]])
                r["rows"].insert(0, dict(k="set", name=f"once_{count}", op="=", value=True))


def fallback(rows, src):
    """文の無い選択肢は、ほかに選べる物が無い時だけ自動で進む道。"""
    for i, r in enumerate(rows):
        if r["k"] != "pick" or not any(o.get("auto") for o in r["options"]):
            continue
        auto = next(o for o in r["options"] if o.get("auto"))
        r["options"] = [o for o in r["options"] if not o.get("auto")]
        none = None
        for o in r["options"]:
            none = expr.both(none, expr.negate(o["if"])) if "if" in o else ["const", False]
            if none == ["const", False]:
                break
        if not r["options"]:
            rows[i:i + 1] = auto["rows"]
            return fallback(rows, src)
        if none == ["const", False]:
            src.miss(auto["n"], "いつでも選べる選択肢があるので、自動で進む道は使われない")
        else:
            rows[i] = dict(k="when", arms=[{"if": expr.both(none, auto.get("if")), "rows": auto["rows"] or [dict(k="note", text="先へ")]}, {"rows": [r]}])


def finish(script, src, leaving=False):
    """印・自動の道・終わりを補い、記法で書けることを確かめる。"""
    counted = {box["if"][1] for box in conditions(script) for box in [dict(box, **{"if": e}) for e in flat(box["if"])] if box["if"][0] == "cmp"}
    for node in script["nodes"]:
        var = src.seen.get(node.pop("was", node["id"])) or src.seen.get(node["id"])
        if var:
            row = dict(k="set", name=var, op="+=" if var in counted else "=", value=1 if var in counted else True)
            if leaving:
                for rows in [*inner(node["rows"]), node["rows"]]:
                    if rows and rows[-1]["k"] in ("jump", "end"):
                        rows.insert(-1, dict(row))
            else:
                node["rows"].insert(0, row)
    for rows in [rows for n in script["nodes"] for rows in [*inner(n["rows"]), n["rows"]]]:
        for i, r in reversed(list(enumerate(rows))):
            if r["k"] == "mark":
                var = src.seen.get(r["name"])
                rows[i:i + 1] = [dict(k="set", name=var, op="+=" if var in counted else "=", value=1 if var in counted else True)] if var else []
    once(script)
    for node in script["nodes"]:
        for rows in [*inner(node["rows"]), node["rows"]]:
            fallback(rows, src)
            # 出て行く行の後ろにある、使われない行き先を外す。文は、誰も来なくても残す。
            stop = next((i for i, r in enumerate(rows) if leaves([r])), len(rows))
            rows[stop + 1:] = [r for r in rows[stop + 1:] if r["k"] not in ("jump", "end")]
        if not leaves(node["rows"]):
            node["rows"].append(dict(k="end", name=ENDING))
        for _, r in everything(dict(nodes=[node])):
            r.pop("n", None)
            r.pop("loose", None)
            for arm in r.get("arms", []):
                if not arm["rows"]:
                    arm["rows"].append(dict(k="note", text="何もしない"))
    known = {n["id"] for n in script["nodes"]}
    lost = sorted({r["to"] for _, r in everything(script) if r["k"] == "jump"} - known)
    if lost:
        src.left.append("行き先の節が無い：" + "、".join(lost))
    return script


def flat(e):
    return [e] if e[0] in ("var", "cmp", "const") else [x for y in e[1:] for x in flat(y)]


def note_name(raw, key):
    return [] if raw == key else [dict(k="note", text=f"元の名：{raw}")]


# --- Yarn --------------------------------------------------------------------
def yarn(raw):
    src, blocks, i = Source(raw), [], 0
    lines = src.lines
    while i < len(lines):
        head, start = {}, i
        while i < len(lines) and lines[i].strip() != "---":
            m = re.match(r"\s*([A-Za-z_]\w*)\s*:\s*(.*)", lines[i])
            if m:
                head[m[1]] = unmask(m[2]).strip()
            elif lines[i].strip() and not lines[i].lstrip().startswith(("#", "//")):
                src.miss(i, "節の見出しの外にある行")
            i += 1
        first = i + 1
        while i < len(lines) and lines[i].strip() != "===":
            i += 1
        if head:
            require("title" in head, f"{start + 1}行：title の無い節")
            if "when" in head:
                src.miss(start, "when の付いた節の束は、別々の節として読んだ")
            blocks.append((head, first, i))
        i += 1
    require(blocks, "Yarn の節（title: と ---）が無い")
    ids, vars_, script = table([h["title"] for h, _, _ in blocks]), {}, dict(title="", vars={}, nodes=[])
    ids.update({h["title"]: h["zs"] for h, _, _ in blocks if h.get("zs")})
    ending = [ENDING]

    def cut(raw):
        body, *tags = re.split(r"\s*#(?=\S)", raw)
        return body.strip(), [t.strip().replace("_", " ") if ":" in t and not t.startswith(("line:", "id:")) else t.strip() for t in tags]

    def depth(i):
        return len(lines[i]) - len(lines[i].lstrip())

    def rows(i, stop, level):
        out, stack = [], []

        def add(*new):
            (stack[-1]["arms"][-1]["rows"] if stack else out).extend(new)

        while i < stop:
            body = lines[i].strip()
            if body and depth(i) < level:
                break
            n, i = i, i + 1
            if not body:
                continue
            if body.startswith("//"):
                note = src.raw[n].split("//", 1)[1].strip()
                if note.startswith("@end"):
                    ending[0] = note[4:].strip()
                else:
                    add(src.ours(n))
                continue
            body = re.sub(r"\s*//.*$", "", body)
            if body.startswith("->"):
                said, tags = cut(body[2:])
                m = re.search(r"<<\s*if\s+(.+?)\s*>>\s*$", said)
                option = dict(k="option", text=unmask(said[:m.start()] if m else said).strip(), n=n, **({"if": src.cond(m[1], n)} if m else {}))
                option.update([("id", ident(t[5:])) for t in tags if t.startswith("line:")])
                j = i
                while j < stop and not lines[j].strip():
                    j += 1
                option["rows"], i = rows(j, stop, depth(j)) if j < stop and depth(j) > depth(n) else ([], i)
                now = stack[-1]["arms"][-1]["rows"] if stack else out
                if now and now[-1]["k"] == "pick":
                    now[-1]["options"].append(option)
                else:
                    now.append(dict(k="pick", options=[option]))
                continue
            m = re.fullmatch(r"<<\s*(.+?)\s*>>\s*(?:#\S+\s*)*", body)
            if not m:
                said, tags = cut(body)
                if re.search(r"\{[^}]*\}|<<|^=>", said):
                    src.miss(n, "変数の埋め込みや文の中の命令は、文のまま残した")
                add(spoken(said, ":", tags))
                continue
            word, _, rest = m[1].partition(" ")
            rest = rest.strip()
            if word == "if":
                block = dict(k="when", arms=[{"if": src.cond(rest, n), "rows": []}])
                add(block)
                stack.append(block)
            elif word in ("elseif", "else", "endif"):
                if not stack:
                    if level:
                        return out, n
                    add(src.lost(n, "対になる <<if>> が無い"))
                elif word == "endif":
                    stack.pop()
                else:
                    stack[-1]["arms"].append(dict(rows=[], **({"if": src.cond(rest, n)} if word == "elseif" else {})))
            elif word == "jump":
                add(dict(k="jump", to=ids.get(unmask(rest), ident(rest))))
            elif word == "stop":
                add(dict(k="end", name=ending[0]))
                ending[0] = ENDING
            elif word in ("declare", "set"):
                row = assign(re.sub(r"\s+as\s+\w+$", "", rest))
                if row is None:
                    add(src.lost(n, "数と true・false の代入だけを読む"))
                elif row and word == "declare":
                    vars_[row["name"]] = row["value"]
                elif row:
                    add(row)
            elif word in ("detour", "return", "once", "endonce", "call", "local", "enum", "case", "endenum"):
                add(src.lost(n, "この命令は読めない"))
            else:
                add(dict(k="stage", text=unmask(m[1])))
        return out, i

    for head, a, b in blocks:
        key, i, body = ids[head["title"]], a, []
        while i < b:
            more, i = rows(i, b, 0)
            body += more
        if not leaves(body):
            body.append(dict(k="end", name=ENDING))
        script["nodes"].append(dict(id=key, was=head["title"], **{k: head[k] for k in ("place", "time") if head.get(k)},
                                    rows=(note_name(head["title"], key) if "zs" not in head else []) + body))
        script.update({"title": head["script"]} if "script" in head else {})
        script.update({"start": key} if "start" in head else {})
        script.update({"box": int(head["box"])} if head.get("box", "").isdigit() else {})
    script["vars"] = vars_
    return finish(script, src, leaving=True), src.left


# --- ink ---------------------------------------------------------------------
CHOICE = re.compile(r"((?:[*+]\s*)+)(?:\(\s*(\w+)\s*\)\s*)?")
GATHER = re.compile(r"((?:-(?!>)\s*)+)(?:\(\s*(\w+)\s*\)\s*)?")


def ink(raw):
    src = Source(re.sub(r"/\*.*?\*/", lambda m: "\n" * m[0].count("\n"), raw, flags=re.S))
    script, meta, ending = dict(title="", vars={}, nodes=[]), {}, [ENDING]
    parts, knot = [("", "", [])], ""
    for n, line in enumerate(src.lines):
        m = re.match(r"\s*(=+)\s*(function\s+)?([A-Za-z_]\w*)\s*(\([^)]*\))?\s*=*\s*$", re.sub(r"//.*$", "", line))
        if m and m[2]:
            src.miss(n, "関数は読めない")
            parts.append((None, "", []))
        elif m:
            knot = m[3] if len(m[1]) > 1 else knot
            parts.append((m[3] if len(m[1]) > 1 else f"{knot}.{m[3]}", knot, []))
            if m[4]:
                src.miss(n, "引数のある節は、引数なしで読んだ")
        else:
            parts[-1][2].append((n, line.strip()))
    known = [k for k, _, _ in parts if k]
    ids, labels = {k: ident(k) for k in known}, {}
    for key, knot, items in parts:
        for _, t in items if key is not None else []:
            if m := re.match(r"(?:[*+]\s*)+\(\s*(\w+)\s*\)|(?:-(?!>)\s*)+\(\s*(\w+)\s*\)", t):
                name = m[1] or m[2]
                labels[f"{knot}.{name}"] = ident(f"{knot}.{name}" if knot else name)
                labels.setdefault(name, labels[f"{knot}.{name}"])

    def find(raw, knot):
        for key in (f"{knot}.{raw}", raw):
            if key in labels or key in ids:
                return labels.get(key) or ids[key]
        return None

    def goto(raw, knot, n):
        if raw in ("END", "DONE"):
            name, ending[0] = ending[0], ENDING
            return dict(k="end", name=name)
        return dict(k="jump", to=find(raw, knot) or ident(raw))

    def cond(raw, n, knot):
        def dotted(m):
            key = find(m[0], knot)
            return src.seen.setdefault(key, "seen_" + re.sub(r"\W", "_", key)) if key else m[0]

        e = src.cond(re.sub(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+", dotted, raw), n)
        for name in expr.names(e):
            key = find(name, knot)
            if key and name not in script["vars"]:
                src.seen[key] = "seen_" + re.sub(r"\W", "_", key)
                e = rename(e, {name: src.seen[key]})
        return e

    def line(t, n, knot):
        """選択肢でも合流でもない1行。"""
        if not t:
            return []
        if t.startswith("//"):
            note = src.raw[n].split("//", 1)[1].strip()
            if note.startswith("@end"):
                ending[0] = note[4:].strip()
                return []
            if note.startswith("@title "):
                script["title"] = note[7:]
                return []
            return [src.ours(n)]
        t = re.sub(r"\s*//.*$", "", t)
        if m := re.match(r"(VAR|CONST)\s+(.*)", t):
            row = assign(m[2])
            if not row:
                return [src.lost(n, "数と true・false の変数だけを読む")]
            script["vars"][row["name"]] = row["value"]
            return []
        if re.match(r"(LIST|INCLUDE|EXTERNAL)\b|<-|->->", t) or re.search(r"->\s*[\w.]+\s*->", t):
            return [src.lost(n, "この書き方は読めない")]
        if t.startswith("TODO"):
            return [dict(k="note", text=unmask(t))]
        if t.startswith("~"):
            row = assign(re.sub(r"^~\s*(temp\s+)?", "", t))
            return [src.lost(n, "数と true・false の代入だけを読む")] if row is None else [row] if row else []
        m = re.fullmatch(r"\{\s*([^{}:|]+?)\s*:\s*([^{}|]*?)\s*(?:\|\s*([^{}|]*?)\s*)?\}\s*(?:->\s*([\w.]+))?", t)
        if m:
            arms = [{"if": cond(m[1], n, knot), "rows": line(m[2], n, knot)}] + ([dict(rows=line(m[3], n, knot))] if m[3] else [])
            return [dict(k="when", arms=arms)] + ([goto(m[4], knot, n)] if m[4] else [])
        body, *tags = t.split("#")
        m = re.search(r"->\s*([\w.]*)\s*$", body)
        body = (body[:m.start()] if m else body).replace("<>", "").strip()
        out = []
        if body:
            if re.search(r"[{}]", body):
                src.miss(n, "文の中の { } は、文のまま残した")
            out.append(spoken(body, ":：", tags))
        elif tags:
            out += [dict(k="stage", text=unmask(tag).strip()) for tag in tags]
        return out + ([goto(m[1], knot, n)] if m and m[1] else [])

    def choice(t, n, knot):
        m = CHOICE.match(t)
        depth, rest, given = len(re.sub(r"\s", "", m[1])), t[m.end():], None
        rest = re.sub(r"\s*//.*$", "", rest)
        while c := re.match(r"\{([^{}]*)\}\s*", rest):
            given, rest = expr.both(given, cond(c[1], n, knot)), rest[c.end():]
        said = re.fullmatch(r"(.*?)\[(.*?)\](.*)", rest)
        if said:
            inside, *tags = said[2].split("#")
            shown, after = said[1] + inside, said[1] + said[3]
        else:
            shown, *tags = rest.split("#")
            shown, after = re.sub(r"->\s*[\w.]*\s*$", "", shown), rest
        row = dict(k="option", text=unmask(shown).strip(), n=n, rows=line(after.strip(), n, knot), **({"if": given} if given else {}))
        row.update([("id", ident(tag.strip()[3:])) for tag in tags if tag.strip().startswith("id:")])
        row.update({} if row["text"] else {"auto": True})
        row.update({"once": True} if "*" in m[1] else {})
        if m[2]:
            row["rows"].insert(0, dict(k="mark", name=find(m[2], knot), n=n))
        return depth, row

    def weave(items, knot, at=0, level=0):
        """* と + の深さ、合流（-）の深さで、入れ子を組む。"""
        out, joined = [], True

        def pick(options):
            nonlocal joined
            if out and out[-1]["k"] == "pick" and not joined:
                out[-1]["options"] += options
            else:
                out.append(dict(k="pick", options=options))
            joined = False

        def add(rows):
            # 条件つきの選択肢の後に続く文は、選択肢より先に出る。
            if out and out[-1].get("loose") and not joined:
                out[-1:-1] = rows
            else:
                out.extend(rows)

        while at < len(items):
            n, t = items[at]
            if CHOICE.match(t):
                depth, row = choice(t, n, knot)
                if depth <= level:
                    break
                more, at = weave(items, knot, at + 1, depth)
                row["rows"] += more
                pick([row])
            elif m := GATHER.match(t):
                if len(re.sub(r"\s", "", m[1])) <= level:
                    break
                joined, at = True, at + 1
                out.extend([dict(k="mark", name=find(m[2], knot), n=n)] if m[2] else [])
                rest = t[m.end():]
                if CHOICE.match(rest):
                    items = [*items[:at], (n, rest), *items[at:]]
                else:
                    add(line(rest, n, knot))
            elif t.startswith("{") and t.count("{") > t.count("}"):
                depth, block = 0, []
                while at < len(items):
                    k, t = items[at]
                    at += 1
                    t = t if t.startswith("//") else re.sub(r"\s*//.*$", "", t)
                    depth += 0 if t.startswith("//") else t.count("{") - t.count("}")
                    block.append((k, t))
                    if depth <= 0:
                        break
                rows = branch(block, knot)
                if len(rows) == 1 and rows[0]["k"] == "pick":
                    pick(rows[0]["options"])
                    out[-1]["loose"] = True
                else:
                    add(rows)
            else:
                add(line(t, n, knot))
                at += 1
        return out, at

    def branch(block, knot):
        """複数行の { }。"""
        n0 = block[0][0]
        k, last = block[-1]
        block = [(n0, block[0][1][1:].strip()), *block[1:-1], (k, last[:last.rindex("}")].strip() if "}" in last else last)]
        arms, subject, depth = [], None, 0
        head = block[0][1]
        body = [b for b in block[1:] if b[1]]
        if head:
            m = re.match(r"([^:]+?)\s*:\s*(.*)$", head)
            if not m or re.match(r"(stopping|shuffle|cycle|once)\b", head):
                return [src.lost(n0, "出るたびに変わる文は読めない"), *[dict(k="note", text=src.raw[n].strip()) for n, _ in body]]
            if not m[2] and body and re.match(r"-\s*(-?\d+|true|false)\s*:", body[0][1]):
                subject = m[1]
            else:
                arms.append([cond(m[1], n0, knot), [(n0, m[2])]])
        for n, t in body:
            m = re.match(r"-(?!>)\s*([^:]+?)\s*:\s*(.*)$", t) if not depth else None
            if m:
                given = None if m[1] == "else" else cond(f"{subject} == {m[1]}" if subject else m[1], n, knot)
                arms.append([given, [(n, m[2])]])
            elif arms:
                arms[-1][1].append((n, t))
            else:
                return [src.lost(n, "この { } は読めない")]
            depth += 0 if t.startswith("//") else t.count("{") - t.count("}")
        made = [dict(rows=weave([i for i in items if i[1]], knot)[0], **({"if": e} if e else {})) for e, items in arms]
        if made and all([r["k"] for r in a["rows"]] == ["pick"] for a in made):
            options, before = [], None
            for a in made:
                here = expr.both(before, a.get("if"))
                options += [dict(o, **({"if": expr.both(here, o.get("if"))} if expr.both(here, o.get("if")) else {})) for o in a["rows"][0]["options"]]
                before = expr.both(before, expr.negate(a["if"])) if "if" in a else before
            return [dict(k="pick", options=options)]
        return [dict(k="when", arms=made)] if made else []

    for key, _, items in parts:
        for i, (n, _) in enumerate(items):
            if m := re.match(r"//\s*@(id|place|time|box)\s+(.*)", src.raw[n].strip()):
                meta.setdefault(key, {})[m[1]] = m[2]
                items[i] = (n, "")
    swap = {ids[k]: v["id"] for k, v in meta.items() if k and "id" in v}
    for key, knot, items in parts:
        if key is None:
            continue
        rows = weave(items, knot)[0]
        if not key and not [r for r in rows if r["k"] != "note"]:
            script.update({"notes": [r["text"] for r in rows]} if rows else {})
            continue
        script["nodes"].append(dict(id=ids[key] if key else "start_", rows=rows, **{k: v for k, v in meta.get(key, {}).items() if k in ("place", "time")}))
    require(script["nodes"], "ink の中身が無い")
    for a, b in zip(script["nodes"], script["nodes"][1:]):
        if not [r for r in a["rows"] if r["k"] != "note"] and b["id"].startswith(a["id"] + "."):
            a["rows"].append(dict(k="jump", to=b["id"]))
    script["nodes"] = split(script["nodes"], src)
    head = script["nodes"][0]
    if head["id"] == "start_" and [r["k"] for r in head["rows"] if r["k"] != "note"] == ["jump"]:
        script["nodes"].pop(0)
        script["start"] = head["rows"][-1]["to"]
        script.update({"notes": [r["text"] for r in head["rows"][:-1]]} if head["rows"][:-1] else {})
    script.update({"box": int(meta[""]["box"])} if meta.get("", {}).get("box", "").isdigit() else {})
    finish(script, src)
    for node in script["nodes"]:
        node["id"] = swap.get(node["id"], node["id"])
    for _, r in everything(script):
        if r["k"] == "jump":
            r["to"] = swap.get(r["to"], r["to"])
    if "start" in script:
        script["start"] = swap.get(script["start"], script["start"])
        if script["start"] == script["nodes"][0]["id"]:
            del script["start"]
    return script, src.left


# --- Twee --------------------------------------------------------------------
TWEE = re.compile(r"\[\[(?P<link>[^\[\]]+)\](?:\[(?P<also>[^\[\]]*)\])?\]|<<(?P<macro>/?[^<>]*(?:<(?!<)[^<>]*|>(?!>)[^<>]*)*)>>"
                  r"|\((?P<word>set|put|if|unless|else-if|elseif|else|link-goto|go-to|goto):\s*(?P<args>[^()]*(?:\([^()]*\)[^()]*)*)\)(?P<open>\s*\[(?!\[))?|(?P<close>\](?!\]))|(?P<line>\n)")


def twee(raw):
    raw = re.sub(r"/\*.*?\*/|/%.*?%/|<!--.*?-->", lambda m: "\n" * m[0].count("\n"), raw, flags=re.S)
    src, script, parts = Source(raw), dict(title="", vars={}, nodes=[]), []
    for n, line in enumerate(src.lines):
        m = re.match(r"::\s*(.*?)\s*(?:\[([^\]]*)\])?\s*(\{.*\})?\s*$", line)
        if m:
            parts.append([unmask(m[1]), (m[2] or "").split(), n, []])
        elif parts:
            parts[-1][3].append(src.raw[n])
        elif line.strip():
            src.miss(n, "最初の節（::）より前にある行")
    start, story = "Start", []
    for name, tags, n, body in parts:
        if name == "StoryTitle":
            script["title"] = " ".join(body).strip()
        elif name == "StoryData":
            try:
                start = json.loads("\n".join(body)).get("start", start)
            except ValueError:
                src.miss(n, "StoryData の JSON が読めない")
        elif name in ("StoryCaption", "StoryMenu", "StoryAuthor", "StorySubtitle", "PassageHeader", "PassageFooter") or {"script", "stylesheet", "widget"} & set(tags):
            src.miss(n, "画面の部品は台本に入れない")
        else:
            story.append((name, n, "\n".join(body)))
    require(story, "Twee の節（::）が無い")
    ids = table([name for name, _, _ in story if name != "StoryInit"])

    def passage(name, first, body):
        out, stack, options, held, n = [], [], [], [""], first + 1

        def here():
            return stack[-1]["block"]["arms"][-1]["rows"] if stack else out

        def flush():
            said, held[0] = held[0].strip(), ""
            if said:
                if re.search(r"(?<![\w$])\$[A-Za-z_]", said):
                    src.miss(n, "変数の埋め込みは、文のまま残した")
                here().append(spoken(said, ":："))

        def given():
            """開いている条件を、全部重ねる。"""
            whole = None
            for s in stack:
                *before, now = s["block"]["arms"]
                for arm in before:
                    whole = expr.both(whole, expr.negate(arm["if"]))
                whole = expr.both(whole, now.get("if"))
            return whole

        def offer(label, to, rows=()):
            e = given()
            options.append(dict(k="option", text=label.strip(), n=n, rows=[*rows, dict(k="jump", to=ids.get(to.strip(), ident(to)))], **({"if": e} if e else {})))

        def sets(raw):
            rows = []
            for piece in re.split(r"[,;]\s*(?=\$)", raw):
                row = assign(piece)
                rows += [src.lost(n, "数と true・false の代入だけを読む")] if row is None else [row] if row else []
            return rows

        def opened(kind, cond, closer):
            flush()
            if kind == "if":
                block = dict(k="when", arms=[{"if": cond, "rows": []}])
                here().append(block)
                stack.append(dict(block=block, closer=closer))
                return
            block = stack[-1]["block"] if stack and closer == ">>" else here()[-1] if here() and here()[-1]["k"] == "when" else None
            if not block or "if" not in block["arms"][-1]:
                here().append(src.lost(n, "対になる if が無い"))
                return
            block["arms"].append(dict(rows=[], **({"if": cond} if cond else {})))
            if closer == "]":
                stack.append(dict(block=block, closer=closer))

        at, link = 0, None
        for m in TWEE.finditer(body + "\n"):
            held[0] += body[at:m.start()]
            at = m.end()
            if m["line"]:
                if link is None:
                    flush()
                n += 1
            elif m["link"]:
                text = m["link"]
                if "->" in text:
                    label, to = text.rsplit("->", 1)
                elif "<-" in text:
                    to, label = text.split("<-", 1)
                else:
                    label, _, to = text.partition("|")
                    to = to or label
                offer(label, to, sets(m["also"]) if m["also"] else ())
                # 地の文の中にあるリンクだけ、文としても残す。
                a, b = body.rfind("\n", 0, m.start()) + 1, (body + "\n").index("\n", at)
                held[0] += label if TWEE.sub("", body[a:b]).strip() else ""
            elif m["macro"] is not None:
                word, _, rest = m["macro"].strip().partition(" ")
                rest = rest.strip()
                if word == "set":
                    flush()
                    here().extend(sets(rest)) if link is None else link["rows"].extend(sets(rest))
                elif word in ("if", "elseif", "else"):
                    opened(word, src.cond(rest, n) if word != "else" else None, ">>")
                elif word == "/if":
                    flush()
                    if stack:
                        stack.pop()
                elif word in ("link", "button"):
                    flush()
                    q = re.findall(r"\"([^\"]*)\"|'([^']*)'", rest)
                    names = [a or b for a, b in q]
                    if j := re.match(r"\[\[([^\]|>-]+)(?:\||->)([^\]]+)\]\]", rest):
                        names = [j[1], j[2]]
                    link = dict(names=names, rows=[])
                elif word in ("/link", "/button") and link:
                    if len(link["names"]) == 2:
                        offer(*link["names"], link["rows"])
                    else:
                        here().append(src.lost(n, "行き先の無いリンクは読めない"))
                    link, held[0] = None, ""
                elif word == "goto":
                    flush()
                    name = rest.strip("\"'[]")
                    if link is not None:
                        link["names"] = [*link["names"][:1], name]
                    else:
                        here().append(dict(k="jump", to=ids.get(name, ident(name))))
                else:
                    flush()
                    here().append(src.lost(n, "この命令は読めない"))
            elif m["word"]:
                word, args = m["word"], m["args"].strip()
                if word in ("set", "put"):
                    flush()
                    here().extend(sets(args))
                elif word in ("link-goto", "go-to", "goto"):
                    names = [a or b for a, b in re.findall(r"\"([^\"]*)\"|'([^']*)'", args)]
                    if word == "link-goto" and names:
                        offer(names[0], names[-1])
                    elif names:
                        flush()
                        here().append(dict(k="jump", to=ids.get(names[0], ident(names[0]))))
                elif m["open"]:
                    cond = src.cond(args, n) if args else None
                    opened("if" if word in ("if", "unless") else "else", expr.negate(cond) if word == "unless" else cond, "]")
                else:
                    here().append(src.lost(n, "この書き方は読めない"))
            elif m["close"]:
                if stack and stack[-1]["closer"] == "]":
                    flush()
                    stack.pop()
                else:
                    held[0] += "]"
        flush()
        if options and not leaves(out):
            out.append(dict(k="pick", options=options))
        return out

    for name, n, body in story:
        rows = passage(name, n, body)
        if name == "StoryInit":
            script["vars"].update({r["name"]: r["value"] for r in rows if r["k"] == "set" and r["op"] == "="})
            continue
        script["nodes"].append(dict(id=ids[name], was=name, rows=note_name(name, ids[name]) + rows))
    if start in ids and ids[start] != script["nodes"][0]["id"]:
        script["start"] = ids[start]
    return finish(script, src), src.left


# --- Ren'Py ------------------------------------------------------------------
STRING = r"\"((?:[^\"\\]|\\.)*)\"|'((?:[^'\\]|\\.)*)'"
STAGE = ("show", "hide", "scene", "play", "stop", "queue", "with", "window", "pause", "voice", "camera", "nvl")


def renpy(raw):
    src, script, people, items = Source(raw), dict(title="", vars={}, nodes=[]), {}, []
    n = 0
    while n < len(src.raw):
        here, line = n, src.raw[n]
        n += 1
        # 引用符が閉じるまでを1行とみなす。
        while n < len(src.raw) and len(re.findall(r"(?<!\\)\"", re.sub(r"'(?:[^'\\\"]|\\.)*'", "", line))) % 2 and not line.lstrip().startswith("#"):
            line += " " + src.raw[n].strip()
            n += 1
        body = re.sub(r"^((?:[^\"'#]|\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*')*)#.*$", r"\1", line).rstrip()
        if body.strip():
            items.append((here, len(body) - len(body.lstrip()), re.sub(r'"""(.*?)"""', lambda m: '"' + m[1].strip() + '"', body.strip())))
    last = [None]

    def text(raw, n):
        raw = re.sub(r"\{rb\}(.*?)\{/rb\}\s*\{rt\}(.*?)\{/rt\}", r"｜\1《\2》", raw)
        if re.search(r"(?<!\{)\{(?!\{)[^{}]*\}", raw):
            src.miss(n, "文字の飾り { } は外した")
        if re.search(r"(?<!\[)\[(?!\[)[^\[\]]*\]", raw):
            src.miss(n, "変数の埋め込みは、文のまま残した")
        raw = re.sub(r"(?<!\{)\{(?!\{)[^{}]*\}", "", raw)
        raw = re.sub(r"\\(.)", lambda m: "\n" if m[1] == "n" else m[1], raw)
        return re.sub(r"\s*\n\s*", "\n", raw.replace("{{", "{").replace("[[", "[").replace("%%", "%")).strip()

    def first(m, k):
        return m[k] if m[k] is not None else m[k + 1]

    def say(t, n):
        m = re.fullmatch(rf"(?:(?:{STRING})|(\w+)((?:\s+[-@]?\w+)*))?\s*(?:{STRING})\s*(.*)", t)
        if not m:
            return None
        code, name = m[3], first(m, 1)
        words = text(first(m, 5), n)
        key = re.search(r"\bid\s+(\w+)", m[7])
        if code == "extend":
            row = dict(k="say", who=last[0], text=words) if last[0] else dict(k="tell", text=words)
        else:
            who = people.get(code, code) if code else name
            last[0] = person(who) if who else None
            row = dict(k="say", who=last[0], text=words) if who else dict(k="tell", text=words)
        if not words:
            return dict(k="note", text="空の文")
        if m[4] and m[4].strip() and row["k"] == "say":
            row["notes"] = {"表情": m[4].strip()}
        return {**row, **({"id": key[1]} if key else {})}

    def block(i, level):
        out = []
        while i < len(items) and items[i][1] >= level:
            n, depth, t = items[i]
            i += 1
            deeper = items[i][1] if i < len(items) and items[i][1] > depth else None

            def skip(i, depth=depth):
                while i < len(items) and items[i][1] > depth:
                    i += 1
                return i

            if m := re.fullmatch(r"label\s+(\.?\w+(?:\.\w+)?)\s*(\(.*\))?(?:\s+hide)?\s*:", t):
                out.append(dict(k="mark", name=ident(m[1].lstrip(".")), n=n))
                if deeper:
                    rows, i = block(i, deeper)
                    out += rows
            elif m := re.fullmatch(r"menu(?:\s+(\w+))?\s*(\(.*\))?\s*:", t):
                out += [dict(k="mark", name=m[1], n=n)] if m[1] else []
                options = []
                while deeper and i < len(items) and items[i][1] >= deeper:
                    k, inside, item = items[i]
                    i += 1
                    o = re.fullmatch(rf"(?:{STRING})\s*(?:\((?:[^()]|\([^()]*\))*\))?\s*(?:if\s+(.+?))?\s*:", item)
                    if o:
                        rows, i = block(i, items[i][1]) if i < len(items) and items[i][1] > inside else ([], i)
                        rows = [r for r in rows if r["k"] != "note" or r["text"] != "pass"]
                        options.append(dict(k="option", text=text(first(o, 1), k), n=k, rows=rows, **({"if": src.cond(o[3], k)} if o[3] else {})))
                    else:
                        out.append(say(item, k) or src.lost(k, "選択肢の中のこの行は読めない"))
                if options:
                    out.append(dict(k="pick", options=options))
            elif m := re.fullmatch(r"(if|elif|else)\b\s*(.*?)\s*:", t):
                rows, i = block(i, deeper) if deeper else ([], i)
                arm = dict(rows=[r for r in rows if r.get("text") != "pass"], **({"if": src.cond(m[2], n)} if m[2] else {}))
                if m[1] == "if":
                    out.append(dict(k="when", arms=[arm]))
                elif out and out[-1]["k"] == "when":
                    out[-1]["arms"].append(arm)
                else:
                    out.append(src.lost(n, "対になる if が無い"))
            elif m := re.fullmatch(r"jump\s+\.?(\w+(?:\.\w+)?)", t):
                out.append(dict(k="jump", to=ident(m[1])))
            elif t == "return":
                out.append(dict(k="end", name=ENDING))
            elif t == "pass":
                out.append(dict(k="note", text="pass"))
            elif m := re.fullmatch(rf"define\s+(\w+)\s*=\s*(?:\w+\.)?Character\(\s*(?:_\(\s*)?(?:{STRING}|None).*", t):
                people[m[1]] = first(m, 2) or ""
            elif m := re.fullmatch(r"(default|\$)\s*(.+)", t):
                row = assign(m[2].replace("True", "true").replace("False", "false"))
                if row and m[1] == "default":
                    script["vars"][row["name"]] = row["value"]
                elif row is None:
                    out.append(src.lost(n, "数と True・False の代入だけを読む"))
                else:
                    out += [row] if row else []
            elif t.split()[0].rstrip(":") in STAGE:
                out.append(dict(k="stage", text=t))
                i = skip(i)
            elif re.match(r"(define|image|init|python|style|screen|transform|translate|while|call|import)\b", t):
                out.append(src.lost(n, "台本の外の定義か、読めない命令"))
                i = skip(i)
            else:
                row = say(t, n)
                out.append(row or src.lost(n, "この行は読めない"))
                i = i if row else skip(i)
        return out, i

    rows = block(0, 0)[0]
    names = [r["name"] for r in rows if r["k"] == "mark"]
    require(names, "Ren'Py の label が無い")
    at = next(i for i, r in enumerate(rows) if r["k"] == "mark")
    script["notes"] = [r["text"] for r in rows[:at] if r["k"] == "note"]
    node = None
    for r in rows[at:]:
        # 一番外の label は、飛んで来る所が無くても節にする。
        if r["k"] == "mark":
            if node and not leaves(node["rows"]):
                node["rows"].append(dict(k="jump", to=r["name"]))
            node = dict(id=r["name"], rows=[])
            script["nodes"].append(node)
        else:
            node["rows"].append(r)
    script["nodes"] = split(script["nodes"], src)
    if "start" in names and script["nodes"][0]["id"] != "start":
        script["start"] = "start"
    return finish(script, src), src.left


# --- TyranoScript ------------------------------------------------------------
VALUE = re.compile(r"([^ =]+)(?: *= *(?:\"([^\"]*)\"|'([^']*)'|`([^`]*)`|([^ \"'`]*)))?")
HELD = re.compile(r"(?<![\w.])(s|t)?f\.([^\W\d][\w$]*)")
DECOR = ("font", "resetfont", "deffont", "mark", "endmark", "nowait", "endnowait", "delay", "resetdelay", "configdelay", "graph")
SETUP = re.compile(r"position\w*|ptext|free|plugin|preload|unload|chara_(?:new|face|layer\w*)|(?:clear|load|config|glyph)\w*|\w*(?:config|opt|button)")
UNREAD = ("call", "return", "dialog", "edit", "commit", "sleepgame", "awakegame", "breakgame")


def chop(line):
    """1行を、文とタグ (名, 値, 元の字) に分ける。"""
    out, said, i = [], "", 0
    while i < len(line):
        if line[i] != "[":
            said, i = (said + line[i + 1:i + 2], i + 2) if line[i] == "\\" else (said + line[i], i + 1)
            continue
        start, deep, quote = i, 0, ""
        while i < len(line):
            c = line[i]
            i += 1
            if quote or c in "\"'`":
                quote = "" if c == quote else quote or c
            elif c in "[]":
                deep += 1 if c == "[" else -1
                if not deep:
                    break
        out += [said] if said else []
        out.append(tag(line[start + 1:i].removesuffix("]")))
        said = ""
    return out + ([said] if said else [])


def tag(raw):
    name, _, rest = raw.strip().partition(" ")
    return name, {m[1]: next((x for x in m.groups()[1:] if x is not None), "").strip() for m in VALUE.finditer(rest)}, raw.strip()


def tyrano(raw, own=""):
    """own は、このファイルの名（拡張子なし）。ほかのファイルへの移動と見分ける。"""
    src, script, items, code, off = Source(raw), dict(title="", vars={}, nodes=[]), [], "", False
    for n, line in enumerate(map(str.strip, src.raw)):
        if code:
            if code in line:
                code = ""
            elif code == "endscript":
                items.append((n, ("js", {}, line)))
        elif off or line == "/*":
            off = line != "*/"
        elif line[:1] in tuple(";*#"):
            items.append((n, (line[0], {}, line[1:].strip())))
        elif line:
            more = [tag(line[1:])] if line[0] == "@" else chop(line.removeprefix("_"))
            items += [(n, x) for x in more]
            code = next(("end" + ("script" if x[0] == "iscript" else "html") for x in more if x[0] in ("iscript", "html")), "")

    # マクロは、使われた所で開く。
    macros, stream = {}, []
    for n, x in items:
        if x[0] == "macro":
            macros[x[1].get("name", "")] = now = []
        elif x[0] == "endmacro":
            now = None
        else:
            (stream if not macros or now is None else now).append((n, x))
    items, fuel = stream, 20000
    heads = {}
    for n, x in items:
        if not isinstance(x, str) and x[0] == "*":
            name, _, more = x[2].partition("|")
            src.miss(n, "同じ名のラベルが前にもある") if name.strip() in heads else heads.update({name.strip(): more.strip()})
    ids, swap, held, people = table(heads), {}, {}, {}
    out, stack, options, ending, told = [], [], [], [ENDING], set()
    page = dict(who="", face="", text="", ruby="", tight=False, meta={}, raw=False)
    link = None

    def here():
        return stack[-1]["arms"][-1]["rows"] if stack else out

    def js(value):
        """f.印 を、記法の印の名へ。英数字で書けない名は v1 から番号を付ける。"""
        def swapped(m):
            if m[0] not in held:
                held[m[0]] = {"s": "sf_", "t": "tf_"}.get(m[1], "") + m[2] if re.fullmatch(expr.NAME, m[2]) else f"v{len(held) + 1}"
            return held[m[0]]
        return HELD.sub(swapped, value)

    def sets(value, n):
        rows = [assign(js(x)) for x in re.split(r"[;,]", value) if x.strip()]
        return [src.lost(n, "数と true・false の代入だけを読む")] if None in rows else [r for r in rows if r]

    def say(value):
        """[ruby] は次の1字に付く。続けて付いていれば、1つの語にまとめる。"""
        kana, page["ruby"] = page["ruby"], ""
        if kana:
            m = re.search(r"｜([^｜《》]*)《([^《》]*)》$", page["text"]) if page["tight"] else None
            page["text"] = (page["text"][:m.start()] + f"｜{m[1]}{value[0]}《{m[2]}{kana}》") if m else page["text"] + f"｜{value[0]}《{kana}》"
        page["text"] += value[1:] if kana else value
        page["tight"] = bool(kana) and len(value) == 1

    def flush():
        said, page["text"] = page["text"].strip(), ""
        if not said:
            return
        who, said = (page["who"], said) if page["raw"] else voiced(page["who"], said)
        who = person(people.get(who, who)) if who else ""
        notes = {**({"表情": page["face"]} if page["face"] and page["who"] else {}), **page["meta"].get("notes", {})}
        here().append(dict(k="say" if who else "tell", text=said, **({"who": who} if who else {}), **({"notes": notes} if notes else {}), **({"id": page["meta"]["id"]} if "id" in page["meta"] else {})))
        page.update(meta={}, raw=False)

    def words(value, n):
        """選択肢の文。HTML を外し、ルビは記法へ。"""
        if value[:1] in ("&", "%"):
            src.miss(n, "変数の埋め込みは、文のまま残した")
        value = re.sub(r"<ruby>(.*?)<rt>(.*?)</rt></ruby>", r"｜\1《\2》", re.sub(r"<br\s*/?>", "\n", value))
        return plain(re.sub(r"<[^<>]*>", "", value)).strip()

    def go(pm, n):
        to, file = pm.get("target", "").lstrip("*"), pm.get("storage", "")
        if file and file.removesuffix(".ks") != own:
            return dict(k="end", name=" ".join(filter(None, [file, to, "へ"])))
        return dict(k="jump", to=ids.get(to) or ident(to) if to else next(iter(ids.values()), "start_"))

    def offer(label, pm, n):
        given = src.cond(js(pm["cond"]), n) if pm.get("cond") else None
        o = dict(k="option", text=label or "（文なし）", n=n, rows=[*sets(pm.get("exp", ""), n), go(pm, n)], way=[(b, len(b["arms"]) - 1) for b in stack], **({"if": given} if given else {}))
        o.update({"id": page["meta"]["id"]} if "id" in page["meta"] else {})
        page["meta"] = {}
        options.append(o)

    def choose():
        """たまった選択肢を1つにまとめる。[if] の中で出した物は、その条件を付ける。"""
        flush()
        now = [(id(b), len(b["arms"]) - 1) for b in stack]
        for o in options:
            way, given = o.pop("way"), None
            for depth, (b, k) in enumerate(way):
                if now[depth:depth + 1] != [(id(b), k)]:
                    for arm in b["arms"][:k]:
                        given = expr.both(given, expr.negate(arm["if"]))
                    given = expr.both(given, b["arms"][k].get("if"))
            given = expr.both(given, o.get("if"))
            o.update({"if": given} if given else {})
        here().append(dict(k="pick", options=options[:]))
        options.clear()

    def act(n, name, pm, body):
        nonlocal link
        if name in ("p", "cm", "er", "ct"):
            flush()
        elif name == "l":
            # 地の文は、文が終わった所のクリック待ちで1つに区切る。台詞は、改ページまでを1つの発話とみる。
            flush() if not page["who"] and page["text"][-1:] in tuple("。！？!?…―」』）") else None
        elif name == "r":
            say("\n") if page["text"] else None
        elif name == "ruby":
            page["ruby"] = words(pm.get("text", ""), n)
        elif name == "emb":
            src.miss(n, "変数の埋め込みは、文のまま残した")
            say(f"[{body}]")
        elif name in DECOR:
            src.miss(n, f"文字の飾り（{name}）は外した") if name not in told else None
            told.add(name)
        elif name == "chara_ptext":
            flush()
            page.update(who=pm.get("name", ""), face=pm.get("face", ""))
        elif name == "eval":
            here().extend(sets(pm.get("exp", ""), n))
        elif name == "jump":
            choose() if options else flush()
            here().append(go(pm, n))
        elif name == "s":
            if options:
                choose()
            else:
                flush()
                here().append(dict(k="end", name=ending[0]))
                ending[0] = ENDING
        elif name in ("glink", "button", "clickable") and not pm.get("role") and (pm.get("target") or pm.get("storage")):
            src.miss(n, "画像の選択肢は、画像の名で読んだ") if name != "glink" else None
            offer(words(pm.get("text") or pm.get("hint") or pm.get("graphic", ""), n), pm, n)
        elif name == "link":
            flush()
            link = pm
        elif name == "endlink" and link:
            label, page["text"] = page["text"], ""
            offer(label.strip(), link, n)
            link = None
        elif name == "title" and not script["title"]:
            script["title"] = pm.get("name", "")
        elif name in UNREAD:
            flush()
            here().append(src.lost(n, "この命令は読めない"))
        elif name not in ("iscript", "html", "endlink"):
            if name == "chara_new" and pm.get("jname"):
                people[pm.get("name", "")] = pm["jname"]
            here().append(dict(k="note", text=f"[{body}]") if SETUP.fullmatch(name) else dict(k="stage", text=body))

    i = 0
    while i < len(items):
        n, x = items[i]
        i += 1
        if isinstance(x, str):
            say(x)
            continue
        name, pm, body = x
        if name == ";":
            word, _, rest = body.partition(" ")
            flush() if word in ("@line", "@raw") else None
            if word == "@line":
                _, notes, key = _tail(" " + rest)
                page["meta"] = {**({"notes": notes} if notes else {}), **({"id": key} if key else {})}
            elif word == "@raw":
                page["raw"] = True
            elif word == "@end":
                ending[0] = rest
            elif word == "@id" and here() and here()[-1]["k"] == "mark":
                swap[here()[-1]["name"]] = rest.strip()
            elif word in ("@title", "@box"):
                script[word[1:]] = int(rest) if rest.isdigit() and word == "@box" else rest
            elif word == "@stage":
                here().append(dict(k="stage", text=unescape(rest)))
            elif word == "@zs":
                here().append(_row(rest))
            elif word != "@about" and re.search(r"\w", body):
                here().append(dict(k="note", text=body))
        elif name == "#":
            flush()
            who, _, face = body.partition(":")
            page.update(who=who.strip(), face=face.strip())
        elif name == "*":
            choose() if options else flush()
            key = ids[body.partition("|")[0].strip()]
            here().append(dict(k="mark", name=key, n=n))
        elif name == "js":
            rows = [assign(js(v)) for v in re.sub(r"(?<!:)//.*$", "", body).split(";") if v.strip()]
            src.miss(n, "JavaScript は、数と true・false の代入だけを読む") if None in rows and "js" not in told else None
            told.update({"js"} if None in rows else ())
            here().extend([dict(k="note", text=body)] if None in rows else [r for r in rows if r])
        elif name in ("if", "ignore"):
            flush()
            if "kag.stat.chara_ptext" in pm.get("exp", ""):  # 書き出した時の、窓の用意
                i = next((k for k in range(i, len(items)) if items[k][1][0] == "endif"), i) + 1
                continue
            given = src.cond(js(pm.get("exp", "")), n)
            block = dict(k="when", arms=[{"if": given if name == "if" else expr.negate(given), "rows": []}])
            here().append(block)
            stack.append(block)
        elif name in ("elsif", "else", "endif", "endignore"):
            flush()
            if not stack:
                here().append(src.lost(n, "対になる [if] が無い"))
            elif name.startswith("end"):
                block = stack.pop()
                if not any(a["rows"] for a in block["arms"]):
                    here().pop()
            else:
                stack[-1]["arms"].append(dict(rows=[], **({"if": src.cond(js(pm.get("exp", "")), n)} if name == "elsif" else {})))
        elif name in macros and fuel > 0:
            fuel -= len(macros[name]) + 1
            fill = lambda v: (pm.get(v[1:].partition("|")[0]) or v.partition("|")[2]) if v[:1] == "%" else v  # noqa: E731
            items[i:i] = [(n, y if isinstance(y, str) else (y[0], {k: fill(v) for k, v in {**(pm if "*" in y[1] else {}), **y[1]}.items() if k != "*"}, y[2])) for _, y in macros[name]]
        elif pm.get("cond") and name not in ("glink", "button", "clickable", "link", "p", "l", "r", "cm"):
            flush()
            block = dict(k="when", arms=[{"if": src.cond(js(pm["cond"]), n), "rows": []}])
            here().append(block)
            stack.append(block)
            act(n, name, pm, body)
            flush()
            stack.pop()
            if not block["arms"][0]["rows"]:
                here().pop()
        else:
            act(n, name, pm, body)
    choose() if options else flush()

    # 最初のラベルより前。初めの値と覚え書きを外し、残れば節にする。
    at = next((k for k, r in enumerate(out) if r["k"] == "mark"), len(out))
    top, notes = [], [f"印 {v} ＝ {k}" for k, v in held.items() if v != k[2:]]
    for r in out[:at]:
        if r["k"] == "set" and r["op"] == "=" and not any(x["k"] in ("when", "pick", "jump") for x in top):
            script["vars"][r["name"]] = r["value"]
        else:
            (notes if r["k"] == "note" else top).append(r["text"] if r["k"] == "note" else r)
    script.update({"notes": notes} if notes else {})
    if [r["k"] for r in top] == ["jump"]:
        script["start"] = top[0]["to"]
    node = dict(id="start_", rows=top)
    script["nodes"] += [node] if top and "start" not in script or at == len(out) else []
    names = {key: name for name, key in ids.items()}
    for r in out[at:]:
        if r["k"] == "mark":
            if not leaves(node["rows"]):
                node["rows"].append(dict(k="jump", to=r["name"]))
            node = dict(id=r["name"], rows=[])
            script["nodes"].append(node)
        else:
            node["rows"].append(r)
    script["nodes"] = split(script["nodes"], src)
    for node in script["nodes"]:
        name = names.get(node["id"], node["id"])
        place, _, time = heads.get(name, "").partition("｜")
        node.update({k: re.sub(r"[｜|]", " ", v).strip() for k, v in (("place", place), ("time", time)) if v.strip()})
        node["rows"][:0] = note_name(name, node["id"]) if node["id"] not in swap else []
    finish(script, src)
    for node in script["nodes"]:
        node["id"] = swap.get(node["id"], node["id"])
    for _, r in everything(script):
        if r["k"] == "jump":
            r["to"] = swap.get(r["to"], r["to"])
    if "start" in script:
        script["start"] = swap.get(script["start"], script["start"])
        if script["start"] == script["nodes"][0]["id"]:
            del script["start"]
    return script, src.left


# --- 入口 --------------------------------------------------------------------
KINDS = {".yarn": yarn, ".ink": ink, ".twee": twee, ".tw": twee, ".rpy": renpy, ".ks": tyrano}


def read(raw, kind, title="", taken=()):
    """→ (記法の全文, 読めなかった行)。ID の無い台詞には、ここで振る。"""
    require(kind in KINDS, "読めるのは " + "・".join(KINDS))
    script, left = KINDS[kind](raw.lstrip("\ufeff").replace("\r\n", "\n"), *([title] if kind == ".ks" else []))
    script["title"] = script.get("title") or title
    body = write(script)
    parse(body, "取り込んだ台本")
    return stamp(body, taken)[0], left


__all__ = ["read", "yarn", "ink", "twee", "renpy", "tyrano", "KINDS"]
