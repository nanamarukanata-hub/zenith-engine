"""場面カード。1場面で何が起き、誰に何が知られ、何が変わるか。"""
from ..base import ident, require, shape, strings, text, whole
from .hours import hours
from .timeline import place, moment, span

CHANNELS = ("main", "side", "item")
KINDS = ("plain", "battle")


def read_card(work, card, name):
    from .work import wrong
    at = f"plan/{name}"
    shape(card, "id at pov cast goal stop beats",
          "time until by branch place person turn stop_mark use reveal mislead threads avoid length changes note title channel kind plot", at)
    ident(card["id"], at + "：id")
    place(card["at"], at + "：at")
    moment(card.get("time"), at + "：time")
    hours(card, at)
    for key in ("goal", "stop"):
        text(card[key], f"{at}：{key}")
    cast = strings(card["cast"], at + "：cast")
    require(cast and set(cast) <= work.people.keys(), f"{at}：cast に、人物表に無い ID がある")
    require(card["pov"] in cast, f"{at}：pov が cast にいない")
    if "length" in card:
        span(card["length"], at + "：length")
    require(card.get("kind", "plain") in KINDS, f"{at}：kind は {'・'.join(KINDS)} のどれか")
    if "plot" in card:
        shape(card["plot"], "id steps", "", at + "：plot")
        ident(card["plot"]["id"], at + "：plot.id")
        require(isinstance(card["plot"]["steps"], list) and card["plot"]["steps"] and all(type(n) is int and n >= 1 for n in card["plot"]["steps"]), f"{at}：plot.steps は、筋の段の番号の配列")
    require(card.get("channel", "main") in CHANNELS, f"{at}：channel は {'・'.join(CHANNELS)} のどれか")
    for key in card.get("use", []):
        require(key in work.facts, f"{at}：use の {key} が facts に無い")
    done = set()
    require(isinstance(card["beats"], list) and card["beats"], f"{at}：beats が空")
    for beat in card["beats"]:
        shape(beat, "id who do", "but mark needs after spend gain optional", at + "：beats")
        key = ident(beat["id"], at + "：beats")
        require(key not in done, f"{at}：beats.{key} が2つある")
        require(beat["who"] in cast, f"{at}：beats.{key} の who が cast にいない")
        text(beat["do"], f"{at}：beats.{key}.do")
        if "but" in beat:
            text(beat["but"], f"{at}：beats.{key}.but")
        require(set(strings(beat.get("after", []))) <= done, f"{at}：beats.{key} の前提が、まだ済んでいない")
        for fact in strings(beat.get("needs", [])):
            require(fact in work.facts, f"{at}：beats.{key}.needs の {fact} が facts に無い")
        for op in ("spend", "gain"):
            for item, amount in beat.get(op, {}).items():
                require(item in work.stock, f"{at}：beats.{key}.{op} の {item} が stock に無い")
                whole(amount, f"{at}：beats.{key}.{op}")
        done.add(key)
    for row in card.get("reveal", []):
        shape(row, "fact to", "beat how", at + "：reveal")
        require(row["fact"] in work.facts, f"{at}：reveal の {row['fact']} が facts に無い")
        require(set(strings(row["to"])) <= {"reader", *work.people}, f"{at}：reveal.to に知らない相手がいる")
        require("beat" not in row or row["beat"] in done, f"{at}：reveal.beat が beats に無い")
    for row in card.get("mislead", []):
        wrong(row, "to", {"reader", *work.people}, at + "：mislead")
        require(row.get("fact") in work.facts, f"{at}：mislead の {row.get('fact')} が facts に無い")
        require("beat" not in row or row["beat"] in done, f"{at}：mislead.beat が beats に無い")
    for row in card.get("threads", []):
        shape(row, "id act", "as", at + "：threads")
        require(row["id"] in work.threads, f"{at}：threads の {row['id']} が伏線表に無い")
        require(row["act"] in ("plant", "touch", "pay", "drop"), f"{at}：threads.act は plant・touch・pay・drop")
    strings(card.get("avoid", []), at + "：avoid")
    for row in card.get("changes", []):
        shape(row, "set to", "was why", at + "：changes")
        text(row["set"], at + "：changes.set")
    return card


def deed(beat):
    """行動の1行。予想の外れ方があれば、つなげて言う。"""
    return beat["do"] + (f"　ところが、{beat['but']}" if beat.get("but") else "")


def changes(card):
    """カードが約束した変化を、出来事の形へ直す。"""
    out = []
    for beat in card["beats"]:
        for op, sign in (("spend", -1), ("gain", 1)):
            out += [{"stock": item, "by": sign * n} for item, n in beat.get(op, {}).items()]
    out += [{"know": r["fact"], "who": list(r["to"]), **({"how": r["how"]} if "how" in r else {})} for r in card.get("reveal", [])]
    out += [{"believe": r["fact"], "who": list(r["to"]), "as": r["as"], "kind": r["kind"], **({"from": r["by"]} if "by" in r else {})} for r in card.get("mislead", [])]
    out += [{"thread": t["id"], "act": t["act"]} for t in card.get("threads", [])]
    used = sorted({*card.get("use", []), *(n for b in card["beats"] for n in b.get("needs", []))})
    out += [{"use": used}] if used else []
    return out + [dict(c) for c in card.get("changes", [])]
