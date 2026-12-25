"""台本の記法 .zs。人が書き、機械が読む。1行に1つの要素を置く。

    # 四分遅れ                                   題
    ~ trust = 0                                  最初の節より前は、変数の初めの値
    == shop ｜ 榊時計店 ｜ 監査前夜              節。ID・場所・時
    （看板の灯だけが消えている）                 演出
    ハル「断るよ。」 [声:追い返す気はない] #k3f9wq  台詞。名を伏せる時は ？？？「誰だ」 [正体:ハル]
    棚の時計が、ばらばらに十時を打つ。           地の文
    ? 記録を破る {showed} +tore -> break         選択肢。条件、立てる印、行き先
        ハル「几帳面だね」                       選んだ直後（字下げ）
    {trust >= 2} ハル「気をつけて」              条件つきの1行。次の行から字下げすれば、まとめて条件が付く
    ~ trust += 1 ／ ~ reveal 事実ID ／ ~ assume {条件}
    -> node ／ => END 結末の名

台詞・地の文・選択肢には、一度だけ固定の ID（#k3f9wq）が付く。行を足しても、ほかの行の ID は動かない。
"""
from hashlib import sha256
import re

from ..base import ZenithError, require
from . import expr

ALPHABET = "23456789abcdefghjkmnpqrstuvwxyz"
NODE = r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}"
ID = re.compile(rf"(?:(?<=[」\]］])\s*|\s+)#({NODE})\s*$")
NOTE = re.compile(r"\s*(?<!\\)[\[［]([^\[\]［］:：]{1,12})[:：]\s*([^\[\]［］]*)[\]］]\s*$")
WHO = r"(?:[?？]{2,6}|[^\s「」『』（）()\[\]［］{}#?？=~+\-/\\、。,.!！:：]{1,24})"
SAY = re.compile(rf"({WHO})(?:[（(]([^（）()]*)[）)])?「(.*)」", re.S)
SET = re.compile(rf"\$?({expr.NAME})\s*(\+=|-=|=)\s*(-?\d+|true|false|True|False)")
END = r"=>(?:\s*END(?=\s|$))?|(?:->|→)\s*END(?=\s|$)"
SHOWN = ("say", "tell")


class Bad(ZenithError):
    pass


def unescape(raw):
    return re.sub(r"\\(.)", lambda m: "\n" if m[1] == "n" else m[1], raw)


def escape(value):
    value = value.replace("\\", "\\\\").replace("\n", "\\n")
    value = re.sub(rf"(?<=[\s」\]］])#(?={NODE}\s*$)", r"\\#", value)
    return re.sub(r"[\[［](?=[^\[\]［］:：]{1,12}[:：][^\[\]［］]*[\]］]\s*$)", r"\\\g<0>", value)


def _ask(value):
    """選択肢の文。矢印・印・条件と読まれる字を逃がす。"""
    return re.sub(rf"->|→|=>|\+(?={expr.NAME})|\{{", r"\\\g<0>", escape(value))


def asks(raw):
    """選択肢の行か。「？？？「誰だ」」は、名を伏せた人の台詞。"""
    return raw[0] in "?？" and not re.match(r"[?？]{2,6}[（(「]", raw)


def actor(row):
    """実際に話している人。名を伏せた枠は、[正体:ハル] で分かる。"""
    return row.get("notes", {}).get("正体") or row["who"]


def visible(value):
    """画面に出る字数。ルビの読みと印は数えない。"""
    return len(re.sub(r"《[^》]*》|｜|\s", "", value))


def _whole(raw):
    """最初の括弧が、行の終わりで閉じるか。閉じれば演出、「（甲）と（乙）」なら地の文。"""
    deep = 0
    for n, c in enumerate(re.sub(r"\\.", "  ", raw)):
        deep += (c in "（(") - (c in "）)")
        if deep < 1:
            return n > 1 and n == len(raw) - 1
    return False


def voiced(who, said):
    """地の文に書き込まれた「【名】台詞」「名「台詞」」を、話者と台詞に分ける。台詞の外側のかぎ括弧は外す。"""
    m = None if who else re.fullmatch(rf"【({WHO})】\s*(.+)", said, re.S)
    if m:
        who, said = m[1], m[2]
    elif not who and (m := SAY.fullmatch(said)) and not m[2]:
        return m[1], m[3]
    return who, re.sub("[「」]", "", said) if who and re.fullmatch(r"「[^「」\n]+」(\n「[^「」\n]+」)*", said) else said


def _tail(raw):
    """行の終わりの ID と注記を外す。"""
    notes, m = {}, ID.search(raw)
    key = m[1] if m else None
    raw = raw[:m.start()] if m else raw
    while m := NOTE.search(raw):
        notes = {m[1].strip(): m[2].strip(), **notes}
        raw = raw[:m.start()]
    return raw.rstrip(), notes, key


def _effect(raw):
    m = re.fullmatch(rf"reveal\s+({NODE})((?:[\s、,]+[^\s、,]+)*)", raw)
    if m:
        return dict(k="reveal", fact=m[1], to=[x for x in re.split(r"[\s、,]+", m[2]) if x])
    m = re.fullmatch(r"assume\s+(.+)", raw)
    if m:
        return {"k": "assume", "if": expr.parse(m[1].strip().removeprefix("{").removesuffix("}"))}
    m = SET.fullmatch(raw)
    if not m:
        raise Bad("~ の後は「印 = true」「数 += 1」「reveal 事実ID」「assume {条件}」のどれか")
    value = m[3].lower() == "true" if m[3][0] in "tTfF" else int(m[3])
    if m[2] != "=" and isinstance(value, bool):
        raise Bad("+= と -= に使えるのは数だけ")
    return dict(k="set", name=m[1], op=m[2], value=value)


def _option(raw):
    """選択肢の行。後ろから、ID・行き先・印・条件を外していく。"""
    m = ID.search(raw)
    row, sets, jump = dict(k="option", text="", **({"id": m[1]} if m else {})), [], []
    raw = raw[:m.start()] if m else raw
    while True:
        raw = raw.rstrip()
        if m := re.search(rf"\s*(?<!\\)(?:{END})([^=>{{}}]*)$", raw):
            jump = [dict(k="end", name=m[1].strip())]
        elif m := re.search(rf"\s*(?<!\\)(?:->|→)\s*({NODE})$", raw):
            jump = [dict(k="jump", to=m[1])]
        elif m := re.search(rf"\s*(?<!\\)\+({expr.NAME})$", raw):
            sets.insert(0, dict(k="set", name=m[1], op="=", value=True))
        elif m := re.search(r"\s*(?<!\\)\{([^{}]*)\}$", raw):
            row["if"] = expr.both(expr.parse(m[1]), row.get("if"))
        else:
            break
        raw = raw[:m.start()]
    if m := re.search(r"(?<!\\)(?:->|→|=>)", raw):
        raise Bad(f"行き先が読めない（{raw[m.start():].strip()[:20]}）。節の ID は英数字と _ . - 。文の中の矢印なら、前に \\ を付ける")
    row["text"] = unescape(raw.strip())
    if not row["text"]:
        raise Bad("選択肢の文が無い")
    return row, sets, jump


def _row(raw):
    """字下げを除いた1行を、1つの要素にする。"""
    if raw.startswith("//"):
        return dict(k="note", text=raw[2:].strip())
    if raw.startswith("\\"):
        body, notes, key = _tail(raw)
        return _text(dict(k="tell", text=unescape(body[1:] if body[1:2] in tuple("?？=-→~+/（({#") else body)), notes, key)
    if m := re.match(END, raw):
        return dict(k="end", name=raw[m.end():].strip())
    if raw.startswith(("->", "→")):
        m = re.fullmatch(rf"(?:->|→)\s*({NODE})", raw)
        if not m:
            raise Bad("-> の後には、行き先の節の ID だけを書く")
        return dict(k="jump", to=m[1])
    if raw.startswith("~"):
        return _effect(raw[1:].strip())
    if m := re.fullmatch(rf"\+({expr.NAME})", raw):
        return dict(k="set", name=m[1], op="=", value=True)
    if _whole(raw):
        return dict(k="stage", text=unescape(raw[1:-1].strip()))
    body, notes, key = _tail(raw)
    if m := SAY.fullmatch(body):
        return _text(dict(k="say", who=m[1], text=unescape(m[3])), {**({"声": m[2].strip()} if m[2] else {}), **notes}, key)
    return _text(dict(k="tell", text=unescape(body)), notes, key)


def _text(row, notes, key):
    if not row["text"].strip():
        raise Bad("文が空")
    row.update({"notes": notes} if notes else {})
    row.update({"id": key} if key else {})
    return row


def parse(source, name="台本"):
    """記法を読む。読めない行は、行番号を付けてまとめて知らせる。"""
    lines, at = [], 0
    for n, raw in enumerate(source.split("\n"), 1):
        body = raw.strip()  # 全角の字下げは、段落の飾りとして落とす
        if body:
            lines.append((n, at, len(raw) - len(raw.lstrip(" \t")), body))
        at += len(raw) + 1
    script, errors = dict(title="", vars={}, nodes=[]), []

    def place(row, n):
        row["line"], row["at"] = lines[n][0], lines[n][1]
        return row

    def rows(i, level):
        """字下げが level 以上の間を読む。"""
        out = []
        while i < len(lines) and lines[i][2] >= level and not lines[i][3].startswith("=="):
            number, _, depth, raw = lines[i]
            deeper = i + 1 < len(lines) and lines[i + 1][2] > depth and not lines[i + 1][3].startswith("==")
            try:
                if asks(raw):
                    option, sets, jump = _option(raw[1:].strip())
                    place(option, i)
                    here, inner, i = i, [], i + 1
                    if deeper:
                        inner, i = rows(i, lines[i][2])
                    if jump and inner and inner[-1]["k"] in ("jump", "end"):
                        raise Bad("行き先が、選択肢の行と字下げの中の両方にある")
                    option["rows"] = [place(r, here) for r in sets] + inner + [place(r, here) for r in jump]
                    if out and out[-1]["k"] == "pick":
                        out[-1]["options"].append(option)
                    else:
                        out.append(place(dict(k="pick", options=[option]), here))
                    continue
                m = re.match(r"\{([^{}]*)\}\s*", raw)
                if m:
                    here, rest = i, raw[m.end():]
                    other = m[1].strip() in ("else", "それ以外")
                    cond = None if other else expr.parse(m[1].strip().removeprefix("else ").strip() or "")
                    chained = other or m[1].strip().startswith("else ")
                    if rest:
                        if asks(rest):
                            raise Bad("選択肢の条件は、文の後ろに書く（? 文 {条件} -> 行き先）")
                        inner, i = [place(_row(rest), i)], i + 1
                    elif deeper:
                        inner, i = rows(i + 1, lines[i + 1][2])
                    else:
                        raise Bad("条件だけの行には、字下げした行が続く")
                    arm = dict(rows=inner, **({"if": cond} if cond else {}))
                    if chained:
                        if not out or out[-1]["k"] != "when" or "if" not in out[-1]["arms"][-1]:
                            raise Bad("{else} の前に、条件のまとまりが無い")
                        out[-1]["arms"].append(arm)
                    else:
                        out.append(place(dict(k="when", arms=[arm]), here))
                    continue
                row = place(_row(raw), i)
                if row["k"] == "note" and out and out[-1]["k"] == "pick" and i + 1 < len(lines) and asks(lines[i + 1][3]):
                    # 選択肢の間の覚え書きで、まとまりを切らない
                    last = out[-1]["options"][-1]["rows"]
                    last.insert(next((n for n, r in enumerate(last) if not flag(r)), len(last)), row)
                else:
                    out.append(row)
            except ZenithError as error:
                errors.append(f"{number}行：{error}")
            i += 1
        return out, i

    i = 0
    while i < len(lines) and not lines[i][3].startswith("=="):
        number, _, _, raw = lines[i]
        try:
            if raw.startswith("#"):
                script["title"] = script["title"] or raw.lstrip("#").strip()
            elif raw.startswith("//"):
                script.setdefault("notes", []).append(raw[2:].strip())
            elif m := re.fullmatch(rf"@(start|box|scene)\s+({NODE})", raw):
                script[m[1]] = int(m[2]) if m[1] == "box" and m[2].isdigit() else m[2]
            elif raw.startswith("~"):
                row = _effect(raw[1:].strip())
                if row["k"] != "set" or row["op"] != "=":
                    raise Bad("最初の節より前に書けるのは、変数の初めの値だけ")
                script["vars"][row["name"]] = row["value"]
            else:
                raise Bad("最初の節（== ID）より前に、本文がある")
        except ZenithError as error:
            errors.append(f"{number}行：{error}")
        i += 1
    seen = set()
    while i < len(lines):
        m = re.fullmatch(rf"==+\s*({NODE})\s*(?:[｜|]\s*(.*?)\s*)?(?:[｜|]\s*(.*?)\s*)?(?:==+)?", lines[i][3])
        node = place(dict(id=m[1] if m else f"?{i}"), i)
        if not m:
            errors.append(f"{lines[i][0]}行：節の見出しは「== ID ｜ 場所 ｜ 時」。ID は英数字と _ . -")
        elif m[1] in seen:
            errors.append(f"{lines[i][0]}行：節 {m[1]} が2つある")
        else:
            node.update({k: v for k, v in (("place", m[2]), ("time", m[3])) if v})
        seen.add(node["id"])
        node["rows"], i = rows(i + 1, 0)
        script["nodes"].append(node)
    require(not errors, f"{name}：" + "／".join(errors[:6]) + (f"／ほか{len(errors) - 6}件" if len(errors) > 6 else ""))
    require(script["nodes"], f"{name}：節（== ID）が無い")
    return script


# --- 書く -------------------------------------------------------------------
def _notes(row):
    return "".join(f" [{k}:{v}]" for k, v in row.get("notes", {}).items()) + (f" #{row['id']}" if "id" in row else "")


def _line(row):
    kind = row["k"]
    if kind == "say":
        return f"{row['who']}「{escape(row['text'])}」{_notes(row)}"
    if kind == "tell":
        body = escape(row["text"])
        plain = body + _notes(row)
        try:
            same = body[0] not in "?？{" and not body.startswith("==") and bare(_row(plain)) == bare(row)
        except ZenithError:
            same = False
        return plain if same else "\\" + plain
    if kind == "stage":
        body = f"（{escape(row['text'])}）"
        return body if _whole(body) else f"（{re.sub('[（(）)]', lambda m: chr(92) + m[0], escape(row['text']))}）"
    if kind == "set":
        value = str(row["value"]).lower() if isinstance(row["value"], bool) else row["value"]
        return f"~ {row['name']} {row['op']} {value}"
    if kind == "reveal":
        return " ".join(["~ reveal", row["fact"], *row["to"]])
    if kind == "assume":
        return f"~ assume {{{expr.text(row['if'])}}}"
    if kind == "jump":
        return f"-> {row['to']}"
    if kind == "end":
        return f"=> END {row['name']}".rstrip()
    return f"// {row['text']}"


def flag(row):
    return row["k"] == "set" and row["op"] == "=" and row["value"] is True


def _rows(rows, pad):
    out = []
    for row in rows:
        if row["k"] == "pick":
            for o in row["options"]:
                inner, head = list(o["rows"]), ""
                if "if" in o:
                    head += f" {{{expr.text(o['if'])}}}"
                while inner and flag(inner[0]):
                    head += f" +{inner.pop(0)['name']}"
                if inner and inner[-1]["k"] in ("jump", "end"):
                    head += " " + _line(inner.pop())
                out += [f"{pad}? {_ask(o['text'])}{head}" + (f" #{o['id']}" if "id" in o else ""), *_rows(inner, pad + "    ")]
        elif row["k"] == "when":
            for n, arm in enumerate(row["arms"]):
                word = "else" if "if" not in arm else ("else " if n else "") + expr.text(arm["if"])
                if len(arm["rows"]) == 1 and arm["rows"][0]["k"] not in ("pick", "when", "note"):
                    out.append(f"{pad}{{{word}}} {_line(arm['rows'][0])}")
                else:
                    out += [f"{pad}{{{word}}}", *_rows(arm["rows"], pad + "    ")]
        else:
            out.append(pad + _line(row))
    return out


def write(script):
    out = [f"# {script['title']}"] if script.get("title") else []
    out += [f"@{k} {script[k]}" for k in ("scene", "start", "box") if script.get(k)]
    out += [f"// {n}" for n in script.get("notes", [])]
    out += [f"~ {k} = {str(v).lower() if isinstance(v, bool) else v}" for k, v in script["vars"].items()]
    for node in script["nodes"]:
        head = " ｜ ".join([node["id"], *([node.get("place", ""), node["time"]] if "time" in node else [node["place"]] if "place" in node else [])])
        out += ["", f"== {head}", *_rows(node["rows"], "")]
    return "\n".join(out).lstrip("\n") + "\n"


def bare(value):
    """行番号などを除いた、中身だけの比べる形。"""
    if isinstance(value, dict):
        return {k: bare(v) for k, v in value.items() if k not in ("line", "at")}
    return [bare(v) for v in value] if isinstance(value, list) else value


# --- 歩く・ID ----------------------------------------------------------------
def walk(rows):
    """入れ子の中まで、書いてある順に。選択肢そのものも返す。"""
    for row in rows:
        yield row
        if row["k"] == "pick":
            for o in row["options"]:
                yield o
                yield from walk(o["rows"])
        elif row["k"] == "when":
            for arm in row["arms"]:
                yield from walk(arm["rows"])


def everything(script):
    for node in script["nodes"]:
        for row in walk(node["rows"]):
            yield node, row


def leaves(rows):
    """必ずほかへ出るか。"""
    rows = [r for r in rows if r["k"] != "note"]
    if not rows:
        return False
    last = rows[-1]
    if last["k"] in ("jump", "end"):
        return True
    if last["k"] == "pick":
        return all(leaves(o["rows"]) for o in last["options"])
    return last["k"] == "when" and "if" not in last["arms"][-1] and all(leaves(a["rows"]) for a in last["arms"])


def speaking(row):
    return row["k"] in (*SHOWN, "option")


def fresh(node, row, taken):
    """中身から作る ID。ぶつかったら塩を足す。"""
    salt = 0
    while True:
        raw = int.from_bytes(sha256("\x1f".join([node["id"], row.get("who", ""), row["text"], str(salt)]).encode()).digest()[:8], "big")
        key = ""
        for _ in range(6):
            raw, n = divmod(raw, len(ALPHABET))
            key += ALPHABET[n]
        if key not in taken and not key.isdigit():
            return key
        salt += 1


def stamp(source, taken=(), name="台本"):
    """ID の無い行にだけ、行末へ ID を足す。ほかの字は1つも動かさない。写して増えた同じ ID は、後のほうを付け直す。"""
    script = parse(source, name)
    taken, lines, added = set(taken), source.split("\n"), 0
    for node, row in everything(script):
        if not speaking(row):
            continue
        old = row.get("id")
        if old and old not in taken:
            taken.add(old)
            continue
        key = fresh(node, row, taken | {r.get("id") for _, r in everything(script)})
        taken.add(key)
        line = lines[row["line"] - 1].rstrip()
        lines[row["line"] - 1] = (ID.sub("", line) if old else line) + f" #{key}"
        added += 1
    return "\n".join(lines), added


def fingerprint(value):
    return sha256(value.encode()).hexdigest()[:10]


# --- 1.x --------------------------------------------------------------------
def from_v1(doc, people=None, scene=None):
    """1.x の script.json。who は、人物の名が記法で書けるなら名へ替える。"""
    people = {k: v for k, v in (people or {}).items() if re.fullmatch(WHO, v)}

    def line(r):
        notes = {jp: r[k] for k, jp in (("voice", "声"), ("face", "表情"), ("stage", "演出")) if k in r and "text" in r}
        body = dict(k="say", who=people.get(r["who"], r["who"]), text=r["text"]) if "who" in r else dict(k="tell", text=r["text"]) if "text" in r else dict(k="stage", text=r["stage"])
        return {**body, **({"notes": notes} if notes else {})}

    def raised(names):
        return [dict(k="set", name=ascii_name(n), op="=", value=True) for n in names]

    def every(names):
        out = None
        for n in names:
            out = expr.both(out, ["var", ascii_name(n)])
        return {"if": out} if out else {}

    nodes = []
    for n in doc["nodes"]:
        rows = [dict(k="assume", **every([f])) for f in n.get("assumes", [])] + raised(n.get("set", [])) + [line(r) for r in n["lines"]]
        if "choices" in n:
            rows.append(dict(k="pick", options=[dict(k="option", text=c["text"], **every(c.get("needs", [])),
                                                     rows=[*raised(c.get("set", [])), *map(line, c.get("reply", [])), dict(k="jump", to=c["next"])]) for c in n["choices"]]))
        else:
            rows.append(dict(k="jump", to=n["next"]) if "next" in n else dict(k="end", name=n["end"]))
        nodes.append(dict(id=n["id"], **{k: n[k] for k in ("place", "time") if k in n}, rows=rows))
    return dict(title=doc["title"], start=doc["start"], box=doc.get("box_limit", 60), vars={}, nodes=nodes, **({"scene": scene} if scene else {}))


def ascii_name(raw):
    """印の名を、条件式で使える形にする。"""
    out = re.sub(r"[^A-Za-z0-9_]", "_", raw)
    return out if re.match("[A-Za-z_]", out) else "f_" + out
