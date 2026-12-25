"""台本の書き出し。どの形でも、台詞・分岐・条件を落とさない。落ちるものがあれば、覚え書きとして残す。"""
import csv
import io
import json
from pathlib import Path
import re
from xml.sax.saxutils import escape as xml, quoteattr

from ..base import digest, read_text, require
from . import expr
from .flow import compile_, first
from .zs import SAY, _line, _notes, actor, escape, everything, fingerprint, leaves, speaking, visible, voiced

# 読み戻す時に台詞と間違える地の文。この形には #tell を付ける。
SPOKEN = re.compile(rf"[^:：「」。、]{{1,40}}?\s*[:：]\s*\S|(?:{SAY.pattern})$")
RUBY = re.compile(r"｜([^｜《》\n]+)《([^《》\n]+)》|([一-龠々〆ヶ]+)《([^《》\n]+)》")


# --- 人が読む ----------------------------------------------------------------
def sheet(script, who=None):
    """読み合わせ。who を渡すと、その役の出番と、直前の一言だけ。"""
    out = [f"# {script.get('title') or '台本'}" + (f"　{who}の台詞" if who else ""), ""]

    def notes(row):
        side = "　".join(f"{k}：{v}" for k, v in row.get("notes", {}).items())
        return f"（{side}）" if side else ""

    def rows(items, pad):
        for r in items:
            kind = r["k"]
            if kind == "say":
                out.append(f"{pad}**{r['who']}**{notes(r)}　{r['text']}  ".rstrip() + "\n")
            elif kind == "tell":
                out.append(f"{pad}{r['text']}{notes(r)}\n")
            elif kind == "stage":
                out.append(f"{pad}*〔{r['text']}〕*\n")
            elif kind == "pick":
                for o in r["options"]:
                    out.append(f"{pad}- ▶ **{o['text']}**" + (f"　〔条件：{expr.text(o['if'])}〕" if "if" in o else "") + "\n")
                    rows(o["rows"], pad + "  ")
            elif kind == "when":
                for arm in r["arms"]:
                    out.append(f"{pad}- 〔{'条件：' + expr.text(arm['if']) if 'if' in arm else 'それ以外'}〕\n")
                    rows(arm["rows"], pad + "  ")
            elif kind == "jump":
                out.append(f"{pad}→ {r['to']}\n")
            elif kind == "end":
                out.append(f"{pad}**終：{r['name']}**\n")
            elif kind == "set":
                out.append(f"{pad}`{_line(r)[2:]}`\n")

    if not who:
        for node in script["nodes"]:
            out.append("## " + "　".join(x for x in (node["id"], node.get("place"), node.get("time")) if x) + "\n")
            rows(node["rows"], "")
        return "\n".join(out).rstrip() + "\n"
    for node in script["nodes"]:
        said = [r for _, r in everything(dict(nodes=[node])) if speaking(r)]
        mine = [n for n, r in enumerate(said) if r["k"] == "say" and actor(r) == who]
        if mine:
            out.append("## " + "　".join(x for x in (node["id"], node.get("place"), node.get("time")) if x) + "\n")
        for n in mine:
            if n and n - 1 not in mine:
                before = said[n - 1]
                out.append(f"> {before.get('who') or ('（選択肢）' if before['k'] == 'option' else '（地の文）')}　{before['text']}\n")
            out.append(f"**{who}**{notes(said[n])}　{said[n]['text']}\n")
    return "\n".join(out).rstrip() + "\n"


def recording(script, who=None):
    """収録表。表計算で開いても文字化けしないよう、頭に印（BOM）を付ける。"""
    out = io.StringIO(newline="")
    w = csv.writer(out, lineterminator="\r\n")
    w.writerow(["番号", "ファイル名", "節", "場所", "時", "話者", "台詞", "声", "表情", "演出", "ほかの指示", "きっかけ", "字数"])
    for node in script["nodes"]:
        before = ""
        for _, r in everything(dict(nodes=[node])):
            if not speaking(r):
                continue
            if r["k"] == "say" and who in (None, actor(r)):
                notes = dict(r.get("notes", {}))
                main = [notes.pop(k, "") for k in ("声", "表情", "演出")]
                w.writerow([r.get("id", ""), f"{node['id']}_{r.get('id', '')}", node["id"], node.get("place", ""), node.get("time", ""), r["who"], r["text"], *main,
                            "　".join(f"{k}：{v}" for k, v in notes.items()), before, visible(r["text"])])
            before = (r["who"] + "「" + r["text"] + "」") if r["k"] == "say" else r["text"]
    return "\ufeff" + out.getvalue()


# --- 訳 ----------------------------------------------------------------------
def xliff(script, lang, words=None, source="ja", box=None):
    """XLIFF 1.2。訳がまだ無い、古い、できている、を state で伝える。"""
    words, out = words or {}, []
    for node in script["nodes"]:
        out.append(f"    <group id={quoteattr(node['id'])}>")
        for _, r in everything(dict(nodes=[node])):
            if not speaking(r):
                continue
            require("id" in r, "番号の無い行がある。先に `zenith script ids` を実行する")
            old = words.get(r["id"])
            state = "needs-translation" if not old else "translated" if old["from"] == fingerprint(r["text"]) else "needs-review-translation"
            hints = [("話者", r["who"])] if r["k"] == "say" else [("種類", "選択肢" if r["k"] == "option" else "地の文")]
            hints += [("場所", node["place"])] if node.get("place") else []
            hints += list(r.get("notes", {}).items())
            wide = f' maxwidth="{box * (1 if lang.split("-")[0] in ("ja", "zh", "ko") else 2)}" size-unit="char"' if box and r["k"] != "option" else ""
            out.append(f"      <trans-unit id={quoteattr(r['id'])}{wide} xml:space=\"preserve\">")
            out.append(f"        <source>{xml(r['text'])}</source>")
            out.append(f"        <target state=\"{state}\">{xml(old['text']) if old else ''}</target>")
            out += [f"        <note>{xml(k)}：{xml(v)}</note>" for k, v in hints] + ["      </trans-unit>"]
        out.append("    </group>")
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<xliff version="1.2" xmlns="urn:oasis:names:tc:xliff:document:1.2">\n  <file original={quoteattr(script.get("title") or "script")} '
            f'source-language="{source}" target-language={quoteattr(lang)} datatype="plaintext">\n  <body>\n' + "\n".join(out) + "\n  </body>\n  </file>\n</xliff>\n")


def swap(script, words):
    """訳に差し替えた台本。訳の無い行は、原文のまま残す。"""
    script = json.loads(json.dumps(script, ensure_ascii=False))
    for _, r in everything(script):
        if speaking(r) and r.get("id") in words:
            r["text"] = words[r["id"]]["text"]
    return script


# --- ほかのエンジン -------------------------------------------------------------
def safe_names(script):
    """節の ID を、英数字と _ だけの、数字で始まらない名へ。"""
    out, used = {}, set()
    for node in script["nodes"]:
        key = re.sub(r"[^A-Za-z0-9_]", "_", node["id"])
        key = key if re.match("[A-Za-z]", key) else "n_" + key
        while key in used:
            key += "_"
        used.add(key)
        out[node["id"]] = key
    out.update({k: out[v] for k, v in script.get("alias", {}).items() if k not in out})
    return out


def _default(value):
    return str(value).lower() if isinstance(value, bool) else str(value)


def _value(row, mark=""):
    name, value = mark + row["name"], _default(row["value"])
    return f"{name} = {value}" if row["op"] == "=" else f"{name} = {name} {row['op'][0]} {value}"


def yarn(script):
    """Yarn Spinner。台詞の番号は #line: に、指示は # のタグに入れる。"""
    names, begin = safe_names(script), first(script)

    def esc(value):
        value = re.sub(r"([\\\[\]{}#<>])", r"\\\1", value.replace("\n", " "))
        return re.sub(r"^(->|=>)", r"\\\1", value).replace("//", "\\/\\/")

    def calm(value):
        """話者でない文の半角コロンは、前が話者名と読まれるので逃がす。"""
        return value.replace(":", "\\:")

    def tags(r):
        out = "".join(f" #{k}:{re.sub(chr(92) + 's', '_', v)}" for k, v in r.get("notes", {}).items())
        return out + (" #tell" if r["k"] == "tell" and SAY.fullmatch(r["text"]) else "") + (f" #line:{r['id']}" if "id" in r else "")

    def still(e, pad):
        """何も変えない代入。空の枝や、続けて並ぶ選択肢を、別のまとまりとして読ませる。"""
        same = "$" + (min(expr.names(e), default="") or next(iter(begin)))
        return f"{pad}<<set {same} to {same}>>"

    def rows(items, pad):
        out = []
        for n, r in enumerate(items):
            kind = r["k"]
            if kind == "say":
                out.append(f"{pad}{r['who']}: {esc(r['text'])}{tags(r)}")
            elif kind == "tell":
                out.append(pad + calm(esc(r["text"])) + tags(r))
            elif kind == "stage":
                out.append(f"{pad}// @stage {r['text']}")
            elif kind == "note":
                out.append(f"{pad}// {r['text']}")
            elif kind in ("reveal", "assume"):
                out.append(f"{pad}// @zs {_line(r)}")
            elif kind == "set":
                out.append(f"{pad}<<set {_value(r, '$')}>>".replace(" = ", " to ", 1))
            elif kind == "jump":
                out.append(f"{pad}<<jump {names.get(r['to'], re.sub(r'[^A-Za-z0-9_]', '_', r['to']))}>>")
            elif kind == "end":
                out += [f"{pad}// @end {r['name']}", f"{pad}<<stop>>"]
            elif kind == "when":
                for m, arm in enumerate(r["arms"]):
                    out.append(pad + (f"<<{'elseif' if m else 'if'} {expr.text(arm['if'], 'yarn')}>>" if "if" in arm else "<<else>>"))
                    inner = rows(arm["rows"], pad)  # 字下げは選択肢の中身の印なので、ここでは下げない
                    out += inner if any(not x.strip().startswith("//") for x in inner) else [*inner, still(r["arms"][0]["if"], pad)]
                out.append(f"{pad}<<endif>>")
                if n + 1 < len(items) and items[n + 1]["k"] == "pick":
                    out.append(still(r["arms"][0]["if"], pad))
            elif kind == "pick":
                for o in r["options"]:
                    out.append(f"{pad}-> {calm(esc(o['text']))}" + (f" <<if {expr.text(o['if'], 'yarn')}>>" if "if" in o else "") + tags(o))
                    out += rows(o["rows"], pad + "    ")
        return out

    out = []
    for n, node in enumerate(script["nodes"]):
        out += [f"title: {names[node['id']]}"] + ([f"zs: {node['id']}"] if names[node["id"]] != node["id"] else [])
        out += [f"{k}: {node[k]}" for k in ("place", "time") if node.get(k)] + (["start: yes"] if node["id"] == script.get("start") and n else []) + ["---"]
        if not n:
            out[1:1] = [f"{k}: {script[v]}" for k, v in (("script", "title"), ("box", "box")) if script.get(v)]
            out += [f"<<declare ${k} = {_default(v)}>>" for k, v in begin.items()]
        out += rows(node["rows"], "") + ["==="]
    return "\n".join(out) + "\n"


def ink(script):
    """ink。選択肢は + で出す（一度きりにするかは、台本の条件が決めている）。"""
    names, begin = safe_names(script), first(script)
    code, _ = compile_(script)

    def esc(value):
        value = re.sub(r"([\\{}\[\]|#<>~])", r"\\\1", value.replace("\n", " ")).replace("//", "\\/\\/").replace("->", "-\\>")
        return re.sub(r"^([*+\-=(!&])", r"\\\1", value)

    def tags(r):
        clean = lambda v: re.sub(r"([\\{}\[\]|#])", r"\\\1", v)  # noqa: E731
        return "".join(f" #{k}:{clean(v)}" for k, v in r.get("notes", {}).items()) + (" #tell" if r["k"] == "tell" and SPOKEN.match(r["text"]) else "") + (f" #id:{r['id']}" if "id" in r else "")

    def tangled(items, inside=False):
        """条件のまとまりの中に選択肢があるか。ink では、その形のままでは合流させられない。"""
        return any(r["k"] == "pick" and (inside or any(tangled(o["rows"], inside) for o in r["options"]))
                   or r["k"] == "when" and any(tangled(a["rows"], True) for a in r["arms"]) for r in items)

    def lowered(node, home):
        """分かれ道ごとに節を分け、全部を行き先でつなぐ。どんな入れ子でも、同じ動きになる。"""
        here = [pc for pc, s in enumerate(code) if s["node"] == node["id"]]
        heads = {here[0]} | {t for pc in here for s in [code[pc]] for t in [s.get("to"), s.get("other"), *(o["to"] for o in s.get("options", []))] if t is not None}
        heads |= {pc + 1 for pc in here if code[pc]["op"] == "test"}
        name = lambda pc: home if pc == here[0] else f"{home}__{pc - here[0]}"  # noqa: E731
        out = []
        for pc in here:
            s = code[pc]
            if pc in heads and pc != here[0]:
                out += ([] if out and out[-1].startswith("-> ") else [f"-> {name(pc)}"]) + ["", f"=== {name(pc)} ==="]
            if s["op"] == "test":
                out += [f"{{ {expr.text(s['cond'], 'ink')}: -> {name(pc + 1)} }}", f"-> {name(s['other'])}"]
            elif s["op"] == "goto":
                out.append(f"-> {name(s['to'])}")
            elif s["op"] == "open":
                out.append("-> DONE")
            elif s["op"] == "pick":
                out += ["+ " + (f"{{ {expr.text(o['cond'], 'ink')} }} " if o["cond"] else "") + f"[{esc(o['row']['text'])}{tags(o['row'])}] -> {name(o['to'])}" for o in s["options"]]
                out.append("-> DONE")
            else:
                out += rows([s["row"]], 0)
        return out

    def rows(items, level):
        out, pad = [], "    " * level
        for r in items:
            kind = r["k"]
            if kind == "say":
                out.append(f"{pad}{r['who']}: {esc(r['text'])}{tags(r)}")
            elif kind == "tell":
                out.append(pad + esc(r["text"]) + tags(r))
            elif kind == "stage":
                out.append(f"{pad}// @stage {r['text']}")
            elif kind == "note":
                out.append(f"{pad}// {r['text']}")
            elif kind in ("reveal", "assume"):
                out.append(f"{pad}// @zs {_line(r)}")
            elif kind == "set":
                out.append(f"{pad}~ {_value(r)}")
            elif kind == "jump":
                out.append(f"{pad}-> {names.get(r['to'], re.sub(r'[^A-Za-z0-9_]', '_', r['to']))}")
            elif kind == "end":
                out += [f"{pad}// @end {r['name']}", f"{pad}-> END"]
            elif kind == "when":
                out.append(f"{pad}{{")
                for arm in r["arms"]:
                    inner = rows(arm["rows"], level + 1)
                    if all(x.strip().startswith("//") for x in inner):
                        # 覚え書きだけの枝を ink は受け付けないので、何も変えない代入を置く。
                        same = min(expr.names(r["arms"][0]["if"]), default="") or next(iter(begin))
                        inner.append(f"{pad}    ~ {same} = {same}")
                    out += [f"{pad}- " + (expr.text(arm["if"], "ink") if "if" in arm else "else") + ":", *inner]
                out.append(f"{pad}}}")
            elif kind == "pick":
                for o in r["options"]:
                    out.append(f"{pad}{'+ ' * (level + 1)}" + (f"{{ {expr.text(o['if'], 'ink')} }} " if "if" in o else "") + f"[{esc(o['text'])}{tags(o)}]")
                    out += rows(o["rows"], level + 1)
                if not all(leaves(o["rows"]) for o in r["options"]):
                    out.append(f"{pad}{'- ' * (level + 1)}".rstrip())
        return out

    out = [f"// @{k} {script[k]}" for k in ("title", "box") if script.get(k)]
    out += [f"VAR {k} = {_default(v)}" for k, v in begin.items()]
    out += [f"-> {names[script.get('start') or script['nodes'][0]['id']]}"]
    for node in script["nodes"]:
        knotted = tangled(node["rows"])
        body = lowered(node, names[node["id"]]) if knotted else rows(node["rows"], 0)
        out += ["", f"=== {names[node['id']]} ==="] + ([f"// @id {node['id']}"] if names[node["id"]] != node["id"] else [])
        out += [f"// @{k} {node[k]}" for k in ("place", "time") if node.get(k)]
        out += body + ([] if knotted or leaves(node["rows"]) else ["-> DONE"])
    return "\n".join(out) + "\n"


# 名前欄を決めていない作品（ひな形のまま）でだけ通る。読み戻す時は、このまとまりを飛ばす。
WINDOW = """[if exp="!TYRANO.kag.stat.chara_ptext"]
[cm]
[clearfix]
[start_keyconfig]
[showmenubutton]
[position layer="message0" page="fore" left="140" top="490" width="1000" height="210" margint="60" marginl="50" marginr="50" marginb="30" visible="true"]
[ptext name="chara_name_area" layer="message0" color="white" size="28" bold="true" x="170" y="505"]
[chara_config ptext="chara_name_area"]
[layopt layer="message0" visible="true"]
[endif]
"""
QUIET = ("set", "stage", "note", "reveal", "assume")


def tyrano(script):
    """TyranoScript。台詞1つが1ページ、選択肢は [glink]。

    [if] の中から飛ぶと、戻り先の控えが溜まり続ける。だから、中で飛ぶ枝と選べる枝は、条件つきの [jump] と番地でつなぐ。
    """
    names, begin = safe_names(script), first(script)
    used = set(names.values())
    test = lambda e: expr.text(e, "js", lambda n: "f." + n)  # noqa: E731
    goto = lambda key: "*" + names.get(key, re.sub(r"[^A-Za-z0-9_]", "_", key))  # noqa: E731

    def attr(value):
        """値は HTML として読まれ、頭の & と % は式と読まれる。"""
        value = xml(value, {'"': "&quot;", "'": "&#39;", "`": "&#96;", "\\": "&#92;", "\n": "<br>"})
        value = RUBY.sub(lambda m: f"<ruby>{m[1] or m[3]}<rt>{m[2] or m[4]}</rt></ruby>", value)
        return f"<span>{value}</span>" if value[0] in "&%" else value

    def ruby(m):
        """ルビは次の1字にしか付かないので、読みを字数で割り振る。"""
        base, kana = (m[1], m[2]) if m[1] else (m[3], m[4])
        cut = [round(n * len(kana) / len(base)) for n in range(len(base) + 1)]
        return "".join((f'[ruby text="{attr(kana[a:b])}"]' if a < b else "") + esc(c) for c, a, b in zip(base, cut, cut[1:], strict=False))

    def esc(value):
        return re.sub(r"[\\\[]", r"\\\g<0>", value)

    def words(value):
        """[ と \\ は逃がす。行の頭の ; # * @ _ は、_ を置くと、ただの字になる。"""
        out, at = "", 0
        for m in RUBY.finditer(value):
            out, at = out + esc(value[at:m.start()]) + ruby(m), m.end()
        out = (out + esc(value[at:])).replace("\n", "[r]")
        return "_" + out if out[0] in ";#*@_" or out[0].isspace() else out

    def spot(home):
        n = 1
        while f"{home}__{n}" in used:
            n += 1
        used.add(f"{home}__{n}")
        return f"{home}__{n}"

    def plain(rows):
        """[if] で囲んでよいか。"""
        return all(r["k"] not in ("jump", "end", "pick") and all(plain(a["rows"]) for a in r.get("arms", [])) for r in rows)

    def sets(rows):
        return ", ".join(f"f.{r['name']} {r['op']} {_default(r['value'])}" for r in rows)

    def line(r):
        """読み戻す時の印。話者や括弧を読み違える文には ;@raw。"""
        who = r.get("who", "")
        return ([f";@line{_notes(r)}"] if r.get("notes") or "id" in r else []) + ([";@raw"] if r["k"] != "option" and voiced(who, r["text"]) != (who, r["text"]) else [])

    def body(items, home):
        out = []
        for n, r in enumerate(items):
            kind = r["k"]
            if kind in ("say", "tell"):
                # 選択肢の直前の文は、ボタンが出ている間も残す。
                ahead = next((x["k"] for x in items[n + 1:] if x["k"] not in QUIET), "")
                out += [*line(r), f"#{r.get('who', '')}", words(r["text"]) + ("" if ahead == "pick" else "[p]")]
            elif kind == "stage":
                out.append(f";@stage {escape(r['text'])}")
            elif kind == "note":
                out.append(f"; {r['text']}")
            elif kind in ("reveal", "assume"):
                out.append(f";@zs {_line(r)}")
            elif kind == "set":
                out.append(f'[eval exp="{sets([r])}"]')
            elif kind == "jump":
                out.append(f'[jump target="{goto(r["to"])}"]')
            elif kind == "end":
                out += [f";@end {r['name']}", "#", "[s]"]
            elif kind == "when" and all(plain(a["rows"]) for a in r["arms"]):
                for m, arm in enumerate(r["arms"]):
                    out.append(f'[{"elsif" if m else "if"} exp="{test(arm["if"])}"]' if "if" in arm else "[else]")
                    out += body(arm["rows"], home)
                out.append("[endif]")
            elif kind == "when":
                leave = ""
                for m, arm in enumerate(r["arms"]):
                    rows = arm["rows"]
                    if "if" in arm and [x["k"] for x in rows] == ["jump"]:
                        out.append(f'[jump target="{goto(rows[0]["to"])}" cond="{test(arm["if"])}"]')
                        continue
                    over = spot(home) if "if" in arm else ""
                    out += [f'[jump target="*{over}" cond="{test(expr.negate(arm["if"]))}"]'] if over else []
                    out += body(rows, home)
                    if not leaves(rows) and m + 1 < len(r["arms"]):
                        leave = leave or spot(home)
                        out.append(f'[jump target="*{leave}"]')
                    out += [f"*{over}"] if over else []
                out += [f"*{leave}"] if leave else []
            elif kind == "pick":
                rest = []
                for o in r["options"]:
                    rows = o["rows"]
                    if rows and rows[-1]["k"] == "jump" and all(x["k"] == "set" for x in rows[:-1]):
                        way = f'target="{goto(rows[-1]["to"])}"' + (f' exp="{sets(rows[:-1])}"' if rows[:-1] else "")
                    else:
                        rest.append((spot(home), rows))
                        way = f'target="*{rest[-1][0]}"'
                    out += [*line(o), f'[glink text="{attr(o["text"])}" {way}' + (f' cond="{test(o["if"])}"' if "if" in o else "") + "]"]
                out.append("[s]")
                after = spot(home) if any(not leaves(rows) for _, rows in rest) else ""
                for m, (key, rows) in enumerate(rest):
                    out += [f"*{key}", *body(rows, home)]
                    out += [f'[jump target="*{after}"]'] if m + 1 < len(rest) and not leaves(rows) else []
                out += [f"*{after}"] if after else []
        return out

    out = [f";@{k} {script[k]}" for k in ("title", "box") if script.get(k)]
    out += [f"; {n}" for n in script.get("notes", [])]
    out += [";@about data/scenario に置き、題名の画面から [jump storage=このファイルの名] で呼ぶ。結末は [s] で止まる"]
    out += ["[iscript]", *(f"f.{k} = {_default(v)}" for k, v in begin.items()), "[endscript]"] if begin else []
    out += ["", ";@about 台詞の窓と名前欄。作品の側で名前欄を決めてあれば、ここは通らない", WINDOW.rstrip()]
    start = script.get("start")
    out += [f'[jump target="{goto(start)}"]'] if start and names.get(start) != names[script["nodes"][0]["id"]] else []
    for node in script["nodes"]:
        home = names[node["id"]]
        head = "｜".join([node.get("place", ""), *([node["time"]] if node.get("time") else [])])
        out += ["", f"*{home}" + (f"|{head}" if head else "")] + ([f";@id {node['id']}"] if home != node["id"] else [])
        out += body(node["rows"], home) + ([] if leaves(node["rows"]) else ["[s]"])
    return "\n".join(out) + "\n"


# --- 試遊 ---------------------------------------------------------------------
def machine(script, words=None):
    """自作のエンジンと試遊が読む、番地つきの命令の列。"""
    code, entry = compile_(script)
    out = []
    for s in code:
        r, op = s.get("row") or {}, s["op"]
        row = {"op": op, "node": s["node"]}
        if op == "pick":
            row["options"] = [{"text": o["row"]["text"], "to": o["to"], **({"id": o["row"]["id"]} if "id" in o["row"] else {}), **({"if": o["cond"]} if o["cond"] else {})} for o in s["options"]]
        elif op == "test":
            row.update({"if": s["cond"], "else": s["other"]})
        elif op == "goto":
            row["to"] = s["to"]
        elif op == "assume":
            row["if"] = r["if"]
        else:
            row.update({k: v for k, v in r.items() if k in ("who", "text", "notes", "id", "name", "value", "fact", "to")})
            row.update({"by": r["op"]} if op == "set" else {})
        out.append(row)
    return dict(title=script.get("title", ""), start=script.get("start") or script["nodes"][0]["id"], vars=first(script), entry=entry,
                places={n["id"]: [n.get("place", ""), n.get("time", "")] for n in script["nodes"]}, code=out, **({"words": words} if words else {}))


def dump(script):
    return json.dumps(machine(script), ensure_ascii=False, indent=1) + "\n"


def play(script, box=60):
    """1枚の HTML。外から何も読まず、送りもしない。"""
    data = json.dumps(dict(machine(script), box=script.get("box") or box), ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    page = read_text(Path(__file__).with_name("play.html"))
    return page.replace("__TITLE__", xml(script.get("title") or "台本")).replace("__KEY__", digest(data)[:12]).replace("__DATA__", data)


__all__ = ["sheet", "recording", "xliff", "swap", "yarn", "ink", "tyrano", "machine", "dump", "play"]
