"""卓の設定の検査。詰まる所、漏れる所、食い違い、駒と判定の書式。

移動・証言・数の検査は、小説と台本で使うものと同じ（check/alibi.py、check/world.py）。
"""
import re

from ..check import alibi, world
from ..check.rules import make
from ..lang.lexicon import Lexicon
from ..lang.speakers import Voice
from ..lang.text import Page
from ..lang.trace import Flat, traces
from ..store.hours import Hours, hm
from ..store.view import View
from .dice import LABEL, SYSTEMS, command, head, under

# 「もう一本は」「木箱を一つ引き上げる」は、全部の数ではなく、一部の話。
PART = re.compile(r"もう(?:一|ひと)|残り|片方|うちの?|を[一二三四五六七八九十\d]+[^、。]{0,3}(?:だけ)?[ぁ-ん一-龠]")


def texts(t):
    """参加者の目に触れる文。→ [(どこの, 文, 書いてよい事実, 話す人)]"""
    begin = set(t.begin)
    out = [("紹介文", t.doc.get("intro", ""), begin, None)]
    for k, s in t.spots.items():
        out.append((f"場所 {k} の読み上げ", s["open"], begin | set(s.get("needs", [])), None))
    for k, c in t.clues.items():
        fine = begin | {*c["gives"], *c.get("needs", []), *t.spots.get(c.get("at"), {}).get("needs", [])}
        out += [(f"手がかり {k}", c["text"], fine, c.get("who")), (f"手がかり {k} の失敗", c.get("fail", ""), fine, None)]
    for k, h in t.handouts.items():
        out += [(f"{k} の公開の文", h["open"], begin, None), (f"{k} の秘密", h.get("secret", ""), begin | set(h.get("knows", [])), None)]
    for k, p in t.pieces.items():
        out.append((f"駒 {k} のメモ", p.get("memo", ""), begin, None))
    return [row for row in out if row[1]]


def leaks(t, where, body, fine, rule="table_leak"):
    flat = Flat(body)
    for key, f in t.work.facts.items():
        if "secret" in f and key not in fine:
            hits = traces(flat, f["secret"])
            if hits:
                yield make(rule, None, body[:60], f"{where}：{key}（{hits[0][3]}）")


def routes(t):
    """手がかりの道。届かない、判定にしくじると止まる、1つしか無い。"""
    best, spots, _ = t.reach()
    sure, *_ = t.reach(lucky=False)
    for key in dict.fromkeys(t.goal):
        ways = [c["id"] for c in t.clues.values() if key in c["gives"]] + [k for k, h in t.handouts.items() if key in h.get("knows", [])]
        if key in t.begin:
            continue
        if key not in best:
            yield make("clue_never", None, "", f"{key}：{t.work.facts[key]['text']}" + (f"（{'・'.join(ways)} は、着けない所にある）" if ways else "（渡す手がかりが無い）"))
        elif key not in sure:
            yield make("clue_stuck", None, "", f"{key}：{t.work.facts[key]['text']}（道は {'・'.join(ways)}）", "error" if len(ways) < 2 else "warn")
        elif len(ways) < 2:
            yield make("clue_single", None, "", f"{key}：{'・'.join(ways)} だけ")
    for key in t.spots.keys() - spots:
        yield make("spot_closed", None, "", f"{key}（{t.spots[key]['name']}）：要る事実 {'・'.join(set(t.spots[key].get('needs', [])) - best)}")
    for key, e in t.ends.items():
        if not set(e.get("needs", [])) <= best:
            yield make("end_closed", None, "", f"{key}（{e['name']}）：{'・'.join(set(e['needs']) - best)}")
    if t.ends and all(e.get("needs") for e in t.ends.values()):
        yield make("end_none", None, "", "どの結末にも needs がある")
    for key, row in t.work.says.items():
        if "kind" in row and row.get("broken") and not set(row["broken"]) & best:
            yield make("lie_closed", None, "", f"{key} {t.work.name(row['who'])}「{row['text']}」：{'・'.join(row['broken'])}")
    for key, h in t.handouts.items():
        for w in h.get("wrong", []):
            if w["fact"] not in best and not w.get("stay"):
                yield make("wrong_stays", None, "", f"{key}「{w['as']}」：{w['fact']} を知る道が無い")


def sources(t):
    """話す人が、それを知っているか。生きているか。"""
    hours = Hours(t.work)
    for key, c in t.clues.items():
        who = c.get("who")
        if not who:
            continue
        for f in c["gives"]:
            known = t.work.facts[f].get("known", ["*"])
            if known != ["*"] and who not in known:
                yield make("clue_unaware", None, "", f"{key}：{t.work.name(who)}は {f} を知らない")
        end = hours.died(who)
        if end and t.start is not None and end.end <= t.start:
            yield make("clue_dead", None, "", f"{key}：{t.work.name(who)}は、{hm(end.end)} に死んでいる（{end.label}）")


def words(t):
    """渡す文が、正本の数・時間割と合っているか。小説の本文と同じ検査に通す。"""
    work, people = t.work, list(t.work.people)
    if not people:
        return
    hours, lexicon = Hours(work), Lexicon(work.words)
    wrong = {f"{k} の秘密": {w["fact"] for w in h.get("wrong", [])} for k, h in t.handouts.items()}
    for where, body, _, who in texts(t):
        card = dict(id="trpg", at=[1, 1], pov=who or people[0], cast=people, goal="", stop="", beats=[], **({"time": t.doc["start"]} if "start" in t.doc else {}))
        page, view = Page(body), View(work, card)
        voices = [Voice(p, who, True, "手がかりの who") for p in page.pieces if p.kind == "say" and who]
        for f in world.world(page, view, lexicon, voices):
            if f["rule"] == "number_conflict" and f.get("fact") not in wrong.get(where, ()) and not PART.search(body):
                yield make("number_conflict", None, f["quote"], f"{where}：{f['detail']}")
        if work.places:
            for f in alibi.words(page, view, voices, hours):
                yield make(f["rule"], None, f["quote"], f"{where}：{f['detail']}")


def pieces(t):
    """駒の値の名前と、判定の書式。"""
    low = under(t.system, t.roll)
    top = SYSTEMS.get(t.system, {}).get("top") if not t.roll else 100 if re.search(r"1D100<=", t.roll, re.I) else None
    for key, p in t.pieces.items():
        labels = [n for _, n in t.labels(p)]
        for n in sorted({n for n in labels if labels.count(n) > 1} | {n for n in labels if n in t.vars}):
            yield make("label_twice", None, "", f"{key}：{n}")
        if len(p.get("status", {})) > 8:
            yield make("status_many", None, "", f"{key}：{len(p['status'])}個")
        for n, v in p.get("status", {}).items():
            if isinstance(v, list) and v[0] > v[1]:
                yield make("value_range", None, "", f"{key}：{n} の現在値 {v[0]} が、最大値 {v[1]} より大きい")
        for n, v in p.get("skills", {}).items():
            v = v[1] if isinstance(v, list) else v
            if low and top and not 0 < v <= top:
                yield make("value_range", None, "", f"{key}：{n} {v}（1〜{top}）")
        for line in p.get("lines", []):
            for n in LABEL.findall(line):
                if n not in labels and n not in t.vars:
                    yield make("label_missing", None, line, f"{key}：{{{n}}}")
            roll = head(line)
            if roll and not roll["fine"]:
                yield make("roll_format", None, line, f"{key}：{roll['fixed']}")
        if not p.get("hide"):
            yield from leaks(t, f"駒 {key} の台詞", "\n".join(p.get("lines", [])), set(t.begin), "piece_open")
    have = {n for p in t.pieces.values() if p.get("pc") for _, n in t.labels(p)}
    levels = SYSTEMS.get(t.system, {}).get("levels", {})
    for key, c in t.clues.items():
        roll = c.get("roll")
        if not roll:
            continue
        if have and roll["skill"] not in have:
            yield make("skill_absent", None, "", f"{key}：{roll['skill']}")
        if not low and "target" not in roll:
            yield make("roll_target", None, "", f"{key}：{command(t.system, t.roll, roll['skill'])}")
        if "level" in roll and (t.roll or roll["level"] not in levels):
            yield make("roll_level", None, "", f"{key}：{roll['level']}（使えるのは {'・'.join(levels) if levels and not t.roll else 'なし'}）")


def inspect(t):
    found = [make(r["rule"], None, "", r["detail"]) for r in alibi.plans(t.work)] if t.work.events or t.work.says else []
    for where, body, fine, _ in texts(t):
        found += leaks(t, where, body, fine)
    for key, c in t.clues.items():
        for f in c["gives"]:
            secret = t.work.facts[f].get("secret")
            if secret and not traces(Flat(c["text"]), secret):
                found.append(make("clue_silent", None, c["text"][:60], f"{key}：{f}（{'・'.join(secret['words'])}）"))
    found += [*routes(t), *sources(t), *words(t), *pieces(t)]
    found.sort(key=lambda f: ("error", "warn", "note").index(f["severity"]))
    unseen = ["手がかりから答えに気づけるか、面白いか、時間内に終わるかは、見ていない。1度、人と遊んで確かめる"]
    if t.start is None:
        unseen.append("start（卓が始まる時刻）が無いので、死んだ人から話を聞いていないかは見ていない")
    if t.system not in SYSTEMS:
        unseen.append(f"{t.system} の判定の書式は、BCDice で確かめていない。書いたとおりに出す")
    if not any(p.get("pc") for p in t.pieces.values()):
        unseen.append("参加者の駒（pc）が無いので、判定に使う技能を誰かが持っているかは見ていない")
    return dict(findings=found, unseen=unseen)
