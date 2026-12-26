"""台本の検査。分岐の穴、道ごとの秘密と行動の抜け、枠の長さ。

小説の検査器をそのまま使うために、台本を話者の分かった本文へ開き、見つけた位置を台本の行へ戻す。
"""
import re

from ..check import alibi, habit, lore, secrets, style, voice, world
from ..check.rules import make
from ..check.secrets import Flat, traces
from ..lang.lexicon import Lexicon
from ..lang.speakers import Voice
from ..lang.text import Page, quote
from ..store.timeline import place as place_at
from ..store.view import View
from . import expr
from .flow import Tour, compile_, kinds, nodes_reached
from .zs import SHOWN, actor, bare, everything, parse, speaking, visible

BOX = 60


def speakers(work):
    """話者の書き方 → 人物の ID。"""
    return {**{n: who for who in work.people for n in work.names(who)}, **{who: who for who in work.people}}


def flat(script, who_is=None):
    """台本を1枚の本文に開く。[(始まり, 終わり, 要素)] で、元の要素へ戻れる。"""
    body, spans, said = "", [], []
    for _, row in everything(script):
        if row["k"] not in (*SHOWN, "stage", "option"):
            continue
        inner = re.sub(r"《[^》]*》|｜", "", row["text"]).replace("\n", "")
        if row["k"] == "say":
            inner = "「" + inner.replace("「", "『").replace("」", "』") + "」"
            said.append((len(body), row))
        spans.append((len(body), len(body) + len(inner), row))
        body += inner + "\n"
    page, voices = Page(body), []
    at = {p.start: p for p in page.pieces if p.kind == "say"}
    for start, row in said:
        who = (who_is or {}).get(actor(row))
        piece = at.get(start) or at.get(start + 1)
        if who and piece:
            voices.append(Voice(piece, who, True, "台本の話者"))
    return page, spans, voices


def back(found, spans):
    """本文の位置を、台本の要素へ戻す。"""
    for f in found:
        row = next((r for a, b, r in spans if f["at"] is not None and a <= f["at"] <= b), None)
        f["row"], f["at"] = row, row["at"] if row else None
        f["end"] = None
    return found


def structure(script, tour, cards=()):
    """分岐の穴。"""
    code, entry, found = tour.code, tour.entry, []

    def add(rule, row, detail="", severity=None, state=None):
        said = row.get("text") or row.get("id", "")
        found.append(make(rule, row.get("at"), said[:40], detail + (("。" if detail else "") + "道：" + tour.route(state) if state else ""), severity, row=row))

    by_id, ids = {n["id"]: n for n in script["nodes"]}, {}
    never = set()
    raised = {r["name"] for _, r in everything(script) if r["k"] == "set"} | script["vars"].keys()
    wanted = set()
    for node, row in everything(script):
        for e, where in [(row.get("if"), row), *((a.get("if"), row) for a in row.get("arms", []))]:
            for name in sorted(expr.names(e)):
                wanted.add(name)
                if name not in raised and (name, node["id"]) not in never:
                    never.add((name, node["id"]))
                    add("flag_never_set", where, name)
        if row["k"] == "jump" and row["to"] not in entry and row["to"] not in cards:
            add("unknown_target", row, row["to"])
        if speaking(row) and "id" in row:
            if row["id"] in ids:
                add("duplicate_id", row, "#" + row["id"])
            ids[row["id"]] = row
    if tour.start not in entry:
        found.append(make("unknown_target", None, "", f"始まりの節 {tour.start}"))
        return found
    number, flag = kinds(script)
    for name in sorted(number & flag):
        found.append(make("type_clash", None, "", name))
    lost = {n for n, _ in never}
    reached = nodes_reached(tour)
    for key, node in by_id.items():
        if key not in reached:
            add("unreachable", node, key, None if tour.whole else "warn")
    for key, state in tour.opened.items():
        add("open_end", by_id[key], key, state=state)
    if not tour.whole:
        found.append(make("too_many_paths", None, "", f"{tour.cap}通りまで調べた"))
    trapped = tour.trapped() if tour.whole else None
    if trapped:
        add("no_ending", by_id[code[trapped[0]]["node"]], state=trapped)
    for pc, step in enumerate(code):
        if step["node"] not in reached:
            continue
        if step["op"] == "pick":
            options = step["options"]
            if pc in tour.shut and not any(expr.names(o["cond"]) & lost for o in options):
                add("stuck", step["row"], " / ".join(o["row"]["text"] for o in options), state=tour.shut[pc])
            if pc in tour.passed and tour.whole:
                for n, o in enumerate(options):
                    if (pc, n) not in tour.offered and not expr.names(o["cond"]) & lost:
                        add("never_offered", o["row"])
            texts = ["".join(o["row"]["text"].split()) for o in options]
            if len(set(texts)) < len(texts):
                add("duplicate_choice", step["row"])
            ways = {}
            for o in options:
                ways.setdefault(repr(bare(o["row"]["rows"])), []).append(o["row"]["text"])
            for same in ways.values():
                if len(same) > 1:
                    add("flat_choice", step["row"], " / ".join(same))
        elif step["op"] == "test" and tour.whole and pc in tour.passed and pc + 1 not in tour.passed and code[pc + 1]["op"] != "goto" and not expr.names(step["cond"]) & lost:
            add("never_shown", code[pc + 1].get("row") or step["row"], "{" + expr.text(step["cond"]) + "}")
    return found, wanted


def boxes(script, limit):
    """枠の長さと、続きすぎる枠。"""
    found = []
    for _, row in everything(script):
        if row["k"] in SHOWN and visible(row["text"]) > limit:
            found.append(make("box_length", row["at"], row["text"][:40], f"{visible(row['text'])}字。1枠は{limit}字まで", row=row))
    for node in script["nodes"]:
        same, last = 0, None
        for row in node["rows"]:
            who = row.get("who") if row["k"] == "say" else None
            if row["k"] in ("note", "set", "reveal", "assume"):
                continue
            same = same + 1 if who and who == last else 1
            last = who
            if who and same == 4:
                found.append(make("monologue", row["at"], row["text"][:40], who, row=row))
    return found


def straight(code, pc):
    """その行へまっすぐ来る、同じ節の並びの頭。"""
    while pc and code[pc - 1]["node"] == code[pc]["node"] and code[pc - 1]["op"] in (*SHOWN, "stage", "set", "reveal", "assume"):
        pc -= 1
    return pc


class Plan:
    """道をたどりながら覚える札と、見張る条件を集める。"""

    def __init__(self, code):
        self.code, self.marks, self.watch, self.notes = code, {}, {}, {}
        self.where = {id(s["row"]): pc for pc, s in enumerate(code) if s.get("row") is not None and s["op"] != "test"}
        self.where.update({id(o["row"]): (pc, n) for pc, s in enumerate(code) if s["op"] == "pick" for n, o in enumerate(s["options"])})

    def mark(self, where, tag):
        self.marks[where] = self.marks.get(where, frozenset()) | {tag}

    def look(self, where, name, test, note):
        self.watch.setdefault(where, []).append((name, test))
        self.notes[name] = note


def scene(plan, script, work, card, lexicon):
    """1場面ぶんの、正本との突き合わせ。道に依る項目は plan へ、依らないものはその場で返す。"""
    who_is, view, found = speakers(work), View(work, card), []
    page, spans, voices = flat(script, who_is)
    place = plan.where
    rows = [r for _, r in everything(script)]
    for p in view.problems:
        if p["rule"] in ("actor_unaware", "use_unknown"):
            found.append(make("actor_unaware", None, "", f"{p['at']}：{p['detail']}", "error"))
    for r in rows:
        if r["k"] == "say" and actor(r) not in who_is:
            found.append(make("unknown_speaker" if actor(r).strip("?？") else "masked_speaker", r["at"], r["text"][:40], actor(r), row=r))
        elif r["k"] == "say" and who_is[actor(r)] not in view.cast:
            found.append(make("absent_person", r["at"], r["text"][:40], actor(r), row=r))
        if r["k"] == "assume":
            plan.look(place[id(r)], ("path_missing", id(r)), lambda env, told, e=r["if"]: not expr.holds(e, env), dict(rule="path_missing", row=r, detail="{" + expr.text(r["if"]) + "}"))
    # 明かす行
    reveals = {}
    for r in rows:
        if r["k"] != "reveal":
            continue
        fact = r["fact"]
        if fact not in work.facts:
            found.append(make("reveal_unknown", r["at"], fact, row=r))
            continue
        to = [who_is.get(w, w) for w in r["to"] if w not in ("reader", "読者")] or [view.pov]
        head = straight(plan.code, place[id(r)])
        plan.mark(head, "fact:" + fact)
        for w in to:
            plan.mark(head, f"fact:{fact}@{w}")
        reveals.setdefault(fact, set()).update(to)
        allowed = view.reveals.get(fact, {}).get("to", [])
        if "secret" in work.facts[fact] and view.secrets.get(fact) in ("hidden", "held", "reader_only") and "reader" not in allowed:
            found.append(make("reveal_unplanned", r["at"], fact, row=r))
    shown = work.facts
    for f in back(secrets.check(page, view, voices, lexicon), spans):
        row, fact = f["row"], f.get("fact")
        if row and row["k"] == "stage" and f["rule"] != "speaker_unaware":
            f = {**make("direction_leak", f["at"], f["quote"], f["detail"]), "row": row}
        elif f["rule"] == "speaker_unaware" and row and row.get("who") and who_is.get(actor(row)) in reveals.get(fact, ()):
            tag = f"fact:{fact}@{who_is[actor(row)]}"
            plan.look(place[id(row)], ("late", fact, id(row)), lambda env, told, tag=tag: tag not in told, dict(rule="speaker_unaware", row=row, detail=f["detail"]))
            continue
        found.append(f)
    # カードが許した秘密でも、明かす行を通らない道で語が出れば漏れになる。
    body = Flat(page.body)
    for fact in reveals:
        if view.secrets.get(fact) != "revealed" or not shown[fact].get("secret"):
            continue
        for rule, a, _, word in traces(body, shown[fact]["secret"]):
            row = next((r for x, y, r in spans if x <= a <= y), None)
            if row and row["k"] != "stage":
                plan.look(place[id(row)], ("early", fact, id(row)), lambda env, told, fact=fact: "fact:" + fact not in told,
                          dict(rule=rule, row=row, detail=f"{fact}：{word}。まだ明かしていない道で出る"))
        plan.look("last", ("skipped", fact), lambda env, told, fact=fact, key=card["id"]: "in:" + key in told and "fact:" + fact not in told, dict(rule="reveal_skipped", row=None, detail=fact))
    size = sum(visible(r["text"]) for r in rows if speaking(r))
    found += back([*world.check(page, view, voices, lexicon, size), *voice.check(work, voices, view.cast), *lore.check(work, page, voices, view, lexicon), *alibi.check(page, view, voices)], spans)
    # 約束した行動の順と、通らない道
    plan.mark(place_of(plan, script), "in:" + card["id"])
    spots = {}
    for b in card["beats"]:
        if not b.get("mark"):
            continue
        stem = re.sub(r"(?<=[一-龠々])[ぁ-ん]{1,2}$", "", b["mark"])
        spots[b["id"]] = [r for a, z, r in spans if stem in page.body[a:z]]
        for r in spots[b["id"]]:
            plan.mark(place[id(r)], f"beat:{card['id']}:{b['id']}")
    for b in card["beats"]:
        tag = f"beat:{card['id']}:{b['id']}"
        if not spots.get(b["id"]):
            continue
        for a in b.get("after", []):
            if spots.get(a):
                # 目印の語は、行動より前に、背景としても出る。前提の後に一度も出ないまま終わる道だけを、順の誤りとする。
                before, after = f"beat:{card['id']}:{a}", f"after:{card['id']}:{a}:{b['id']}"
                for r in spots[b["id"]]:
                    plan.mark(place[id(r)], (before, after))
                plan.look("last", ("order", card["id"], b["id"], a), lambda env, told, tag=tag, before=before, after=after: {tag, before} <= told and after not in told,
                          dict(rule="beat_order", row=spots[b["id"]][0], detail=f"{b['id']} が、前提の {a} より先"))
        if not b.get("optional"):
            plan.look("last", ("beat", card["id"], b["id"]), lambda env, told, tag=tag, key=card["id"]: "in:" + key in told and tag not in told,
                      dict(rule="beat_skipped", row=None, detail=f"{b['id']}：{b['do']}"))
    found += back([*notation(page), *style.house(page, work.rules)], spans)
    return found


def notation(page):
    """台詞の括弧は台本の記法なので、その前の句点は、作品の流儀として通す。"""
    return [f for f in style.notation(page, False) if f["rule"] != "period_in_quote"]


def targets(work):
    """行き先にしてよい場面。まだカードの無い次の場面も、出口に書いてあれば通す。"""
    return set(work.cards) | {x for c in work.cards.values() for x in c.get("exits", [])}


def place_of(plan, script):
    return next(pc for pc, s in enumerate(plan.code) if s["node"] == script["nodes"][0]["id"])


def merge(parts):
    """場面ごとの台本を1本につなぐ。場面の ID は、その最初の節の別名になる。"""
    out = dict(title=parts[0][1].get("title", ""), vars={}, nodes=[], alias={})
    clash = []
    for key, script in parts:
        for name, value in script["vars"].items():
            if out["vars"].setdefault(name, value) != value:
                clash.append(f"変数 {name} の初めの値が、場面ごとに違う")
        have = {n["id"] for n in out["nodes"]}
        clash += [f"節 {n['id']} が、2つの場面にある" for n in script["nodes"] if n["id"] in have]
        out["nodes"] += [n for n in script["nodes"] if n["id"] not in have]
        if key:
            out["alias"][key] = script["nodes"][0]["id"]
    first = parts[0][1]
    out["start"] = first.get("start") or first["nodes"][0]["id"]
    return out, clash


def check(parts, work=None, focus=None, cards=()):
    """parts は [(カードか None, 台本)]。focus を渡すと、その場面の指摘だけを返す（ほかの場面は、道を作るために使う）。"""
    whole, clash = merge([(c["id"] if c else None, s) for c, s in parts])
    code, _ = compile_(whole)
    plan, found = Plan(code), [make("type_clash", None, "", c) for c in clash]
    lexicon = Lexicon(work.words) if work else None
    for card, script in parts:
        if card and (focus is None or card["id"] == focus):
            mine = scene(plan, script, work, card, lexicon)
        else:
            mine = []
            page, spans, _ = flat(script)
            if focus is None:
                mine = back(notation(page), spans)
                names = speakers(work) if work and work.people else None
                for _, r in everything(script):
                    if r["k"] == "assume":
                        plan.look(plan.where[id(r)], ("path_missing", id(r)), lambda env, told, e=r["if"]: not expr.holds(e, env),
                                  dict(rule="path_missing", row=r, detail="{" + expr.text(r["if"]) + "}"))
                    if names and r["k"] == "say" and actor(r) not in names:
                        mine.append(make("unknown_speaker" if actor(r).strip("?？") else "masked_speaker", r["at"], r["text"][:40], actor(r), row=r))
        if focus is None or card and card["id"] == focus:
            mine += boxes(script, script.get("box") or (work and work.config.get("box")) or BOX)
        found += [dict(f, scene=card["id"] if card else None) for f in mine]
    tour = Tour(whole, plan.watch, plan.marks)
    shaped = structure(whole, tour, cards)
    shape, wanted = shaped if isinstance(shaped, tuple) else (shaped, set())
    owner = {id(r): card["id"] if card else None for card, s in parts for n in s["nodes"] for r in [n, *(x for _, x in everything(dict(nodes=[n])))]}
    for name, state in tour.hits.items():
        note = plan.notes[name]
        row = note["row"] or {}
        shape.append(make(note["rule"], row.get("at"), row.get("text", "")[:40], note["detail"] + "。道：" + tour.route(state), row=note["row"],
                          scene=name[1] if name[0] in ("beat", "order") else None))
    if focus is None:
        for n in sorted({r["name"] for _, r in everything(whole) if r["k"] == "set"} - wanted):
            row = next(r for _, r in everything(whole) if r["k"] == "set" and r["name"] == n)
            shape.append(make("unused_flag", row["at"], n, row=row))
    for f in shape:
        f["scene"] = owner.get(id(f.get("row"))) or f.get("scene")
        if focus is None or f["scene"] in (focus, None) and (f["scene"] or f["rule"] in ("type_clash", "too_many_paths", "reveal_skipped")):
            found.append(f)
    return found, tour, whole


def metrics(tour, script, cast=None):
    """量と、合流の一覧。"""
    lines, arrive = {}, {}
    for node, row in everything(script):
        if row["k"] == "say":
            lines[actor(row)] = lines.get(actor(row), 0) + 1
        if row["k"] == "jump":
            arrive.setdefault(row["to"], []).append(node["id"])
    size = tour.lengths()
    return dict(節=len(script["nodes"]), 選択肢=sum(r["k"] == "option" for _, r in everything(script)), 結末=sorted(tour.ends) + [f"→ {k}" for k in tour.exits],
                字数=sum(visible(r["text"]) for _, r in everything(script) if speaking(r)),
                一周の字数=f"{size['short']}〜{size['long'] if size['long'] is not None else '（くり返せる）'}" if size["short"] is not None else None,
                台詞の数=dict(sorted(lines.items(), key=lambda x: -x[1])), 合流={k: list(dict.fromkeys(v)) for k, v in arrive.items() if len(v) > 1})


def scenes(work, but=None, branch=None):
    """作品の台本を、場面の順に。確定稿が無ければ、いまの稿を使う。"""
    from ..store.commit import latest
    out, lineage = [], work.lineage(branch)
    for key, card in work.cards.items():
        if key == but or card.get("branch", work.branch) not in lineage:
            continue
        body = latest(work, key)
        if body is not None:
            out.append((card, parse(body, key)))
    return out


def used_ids(work, but=None):
    return {r["id"] for _, s in scenes(work, but) for _, r in everything(s) if speaking(r) and "id" in r}


def inspect(work, card, body):
    """1場面の台本を、小説の稿と同じ形の結果で返す。前後の場面は、そこへ着く道を作るために使う。"""
    script = parse(body, card["id"])
    parts = [p for p in scenes(work, card["id"], card.get("branch")) if place_at(p[0]["at"]) < place_at(card["at"])] + [(card, script)]
    found, tour, _ = check(parts, work, card["id"], targets(work))
    sheet, spans, _ = flat(script)
    found += back(habit.check(work, card, sheet), spans)
    page = Page(body)
    for f in found:
        f.pop("row", None)
        f["line"] = page.line(f["at"]) if f["at"] is not None else None
        f["quote"] = f["quote"] or (quote(body, f["at"]) if f["at"] is not None else "")
    return found, sum(visible(r["text"]) for _, r in everything(script) if speaking(r))
