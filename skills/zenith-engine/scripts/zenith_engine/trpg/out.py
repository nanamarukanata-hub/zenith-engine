"""書き出し。進行役の資料、全員に配る紙、1人ずつ渡す秘密、読み上げ文、ココフォリアの駒。

駒は、ココフォリアの Clipboard API（beta、v1.19.0）の形。画像は外から設定できない決まりなので、入れない。
"""
import json

from ..base import require, write_text
from ..store.hours import minute
from .check import inspect
from .dice import SYSTEMS, command


def piece(t, key):
    """駒1つ。盤面に貼り付ける JSON。"""
    p = t.pieces[key]
    data = dict(name=t.name(p), memo=p.get("memo", ""))
    if "initiative" in p:
        data["initiative"] = p["initiative"]
    if "url" in p:
        data["externalUrl"] = p["url"]
    data["status"] = [dict(label=n, value=v[0], max=v[1]) if isinstance(v, list) else dict(label=n, value=v, max=v) for n, v in p.get("status", {}).items()]
    data["params"] = [dict(label=n, value=str(v)) for n, v in p.get("params", {}).items()]
    data["params"] += [dict(label=n, value=str(v[1] if isinstance(v, list) else v)) for n, v in p.get("skills", {}).items()]
    if p.get("hide"):
        data["secret"] = True
    if "color" in p:
        data["color"] = p["color"]
    data["commands"] = "\n".join([*(command(t.system, t.roll, n, dice=v[0] if isinstance(v, list) else None) for n, v in p.get("skills", {}).items()), *p.get("lines", [])])
    return dict(kind="character", data=data)


def ask(t, c):
    """手がかりの判定の行。"""
    r = c.get("roll")
    return command(t.system, t.roll, r["skill"], r.get("target"), r.get("level"), r.get("dice")) if r else ""


def cell(value):
    return str(value).replace("|", "／").replace("\n", "<br>")


def grid(head, rows):
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(map(cell, r)) + " |" for r in rows), ""] if rows else []


def clue(t, c):
    fact = lambda k: t.work.facts[k]["text"]  # noqa: E731
    out = [f"- **{c['id']}**　{c['text']}"]
    if "needs" in c:
        out.append("  - 出す条件：" + "／".join(map(fact, c["needs"])))
    if "roll" in c:
        out.append(f"  - 判定：`{ask(t, c)}`")
        out.append(f"  - 失敗したら：{c['fail']}" if "fail" in c else "  - 失敗したら：渡さない")
    if c["gives"]:
        out.append("  - 分かること：" + "／".join(map(fact, c["gives"])))
    return out


def keeper(t):
    """進行役だけが読む資料。真相を全部含む。"""
    work, doc = t.work, t.doc
    fact = lambda k: work.facts[k]["text"]  # noqa: E731
    size = [f"{n} {doc[k][0]}〜{doc[k][1]}{u}" for k, n, u in (("players", "参加者", "人"), ("hours", "時間", "時間")) if k in doc]
    out = [f"# {work.config['title']}　進行役の資料", "", "真相がすべて書いてある。参加者には見せない。", "",
           f"仕組み：{SYSTEMS.get(t.system, {}).get('name', t.system)}（BCDice の ID は `{t.system}`）" + "".join("　" + s for s in size), ""]
    out += ["## 紹介文", "", doc["intro"], ""] if "intro" in doc else []
    out += ["## 真相", "", "**解決に要ること**", "", *(f"- {fact(k)}" for k in t.goal), ""]
    rest = [k for k, f in work.facts.items() if k not in t.goal and f.get("known", ["*"]) != ["*"]]
    out += ["**ほかに、知る人の限られること**", "", *(f"- {fact(k)}（知る人：{'・'.join(work.name(w) for w in work.facts[k]['known'])}）" for k in rest), ""] if rest else []
    if work.events:
        when = sorted(work.events.values(), key=lambda e: (minute(e["time"]) or 0, e["id"]))
        out += ["**裏で起きたこと**", "", *grid(["時刻", "場所", "出来事", "いた人"], [(e["time"] + ("〜" + e["until"].split()[-1] if "until" in e else ""), work.places[e["place"]]["name"] if e.get("place") else "", e["do"], "・".join(work.name(w) for w in e["who"])) for e in when])]
    cast = [w for w in work.people if any(c.get("who") == w for c in t.clues.values()) or any(p.get("who") == w for p in t.pieces.values()) or any(s["who"] == w for s in work.says.values())]
    if cast:
        out += ["## 人物", ""]
    for w in cast:
        p = work.people[w]
        out += [f"### {p['name']}", ""]
        out += [f"- {n}：{p[k]}" for k, n in (("role", "役"), ("voice", "話し方"), ("want", "欲しいもの"), ("limit", "越えない線")) if k in p]
        knows = [fact(k) for k, f in work.facts.items() if w in f.get("known", [])]
        out += ["- 知っていること：" + "／".join(knows)] if knows else []
        for s in (s for s in work.says.values() if s["who"] == w):
            kind = {"lie": "嘘", "mistake": "思い違い"}.get(s.get("kind"))
            out.append(f"- 訊かれればこう言う：「{s['text']}」" + (f"（{kind}。{s['why']}" + (f"。崩せる事実：{'／'.join(map(fact, s['broken']))}" if s.get("broken") else "") + "）" if kind else ""))
        out.append("")
    if t.spots:
        out += ["## 場所", ""]
    for k, s in t.spots.items():
        out += [f"### {s['name']}", "", f"> {s['open']}", ""]
        out += ["行ける条件：" + "／".join(map(fact, s["needs"])), ""] if s.get("needs") else []
        out += [x for c in t.clues.values() if c.get("at") == k for x in clue(t, c)] + [""]
    loose = [c for c in t.clues.values() if "at" not in c]
    out += ["## 人から聞けること・そのほか", ""] if loose else []
    for who in dict.fromkeys(c.get("who") for c in loose):
        out += [f"### {work.name(who) if who else '場所を選ばない'}", "", *(x for c in loose if c.get("who") == who for x in clue(t, c)), ""]
    ways = lambda k: "、".join([c["id"] + ("（判定）" if "roll" in c else "") for c in t.clues.values() if k in c["gives"]] + [h for h, r in t.handouts.items() if k in r.get("knows", [])])  # noqa: E731
    out += ["## 早見表：何が、どこで分かるか", "", *grid(["事実", "道"], [(fact(k), ways(k)) for k in dict.fromkeys([*t.goal, *(f for c in t.clues.values() for f in c["gives"])])])]
    if t.handouts:
        out += ["## 役ごとの秘密", ""]
        for k, h in t.handouts.items():
            out += [f"- **{k} {h['name']}**　{h.get('secret', '（秘密なし）')}"]
            out += [f"  - 思い違い：「{w['as']}」。本当は、{fact(w['fact'])}" for w in h.get("wrong", [])]
        out.append("")
    if t.ends:
        out += ["## 結末", ""]
        for e in t.ends.values():
            out += [f"### {e['name']}", "", "条件：" + ("／".join(map(fact, e["needs"])) if e.get("needs") else "ほかの結末に着けなかった時"), "", e["text"], ""]
    out += ["## 部屋の変数", "", "ココフォリアの「ルーム変数」に、始める前に足す。", "", *grid(["ラベル", "値"], t.vars.items())] if t.vars else []
    return "\n".join(out).rstrip() + "\n"


def players(t):
    """全員に配ってよい紙。"""
    out = [f"# {t.work.config['title']}", ""] + ([t.doc["intro"], ""] if "intro" in t.doc else [])
    out += [f"仕組み：{SYSTEMS.get(t.system, {}).get('name', t.system)}", ""]
    for k, h in t.handouts.items():
        out += [f"## {k} {h['name']}", "", h["open"], ""]
    return "\n".join(out).rstrip() + "\n"


def emit(t, folder):
    """全部を書き出す。誤りが残っているうちは出さない。"""
    result = inspect(t)
    errors = [f for f in result["findings"] if f["severity"] == "error"]
    require(not errors, "誤りが残っているので、書き出さない。\n" + "\n".join(f"- {f['title']}：{f['detail']}　→ {f['fix']}" for f in errors))
    files = {"keeper.md": keeper(t), "players.md": players(t)}
    for k, h in t.handouts.items():
        if "secret" in h:
            files[f"secret/{k}.md"] = f"# {k} {h['name']}（あなただけの秘密）\n\n{h['secret']}\n"
    if t.spots:
        files["read-aloud.md"] = f"# {t.work.config['title']}　読み上げ文\n\nココフォリアの「シナリオテキスト」に、題と本文を1つずつ移す。参加者には先に見せない。\n\n" + "\n".join(f"## {s['name']}\n\n{s['open']}\n" for s in t.spots.values())
    for k in t.pieces:
        files[f"piece/{k}.json"] = json.dumps(piece(t, k), ensure_ascii=False) + "\n"
    for name, body in files.items():
        write_text(folder / name, body)
    return dict(folder=str(folder), files=list(files), warnings=[f"{f['title']}：{f['detail']}" for f in result["findings"]], unseen=result["unseen"],
                next="piece の中身を1つずつコピーして、ココフォリアの盤面に貼る。keeper.md・read-aloud.md・secret/ は、参加者に渡す相手を間違えない")
