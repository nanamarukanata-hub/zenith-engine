"""会話の設計。本文の前に、台詞と動きだけを決める。

本文を書く役は、視点人物の知ることしか知らない。会話を設計する役は、全員の腹の内を知っている。
隠し事のある人の受け答えは、ここで決めておかないと、隠し事の無い人と同じになる。
書く役へは、検査を通った台詞と動き、外から見える態度、視点人物自身の本音だけを渡す。
"""
from ..base import digest, load, require, save, shape
from ..check import lore, secrets, voice, world
from ..check.gap import planned
from ..lang.lexicon import Lexicon
from ..lang.speakers import Voice
from ..lang.text import Page
from ..store.view import View

TRIES = 2
FIELDS = ("aim", "front", "under", "unknown")
# 話し方の好みの問題は、書いた後の検査で見る。ここで落とすのは、正本に反する所と、漏れだけ。
SOFT = {"voice_ending", "voice_polite", "voice_habit", "voice_other"}


def wanted(work, card):
    """ゲームでは、台本そのものが会話なので、作品を作る時に切ってある（cli.new）。"""
    return bool(work.config.get("talk")) and len(set(card["cast"])) > 1


def path(work, key):
    return work.root / "plan" / "talk" / f"{key}.json"


def saved(work, card):
    """この場面の設計。カードが変わっていたら、無かったことにする。"""
    target = path(work, card["id"])
    doc = load(target) if target.is_file() else {}
    return doc if doc.get("card") == digest(card)[:16] else {}


def ready(work, card):
    doc = saved(work, card)
    return doc if doc and "refused" not in doc else None


def read(work, card, doc):
    """返事の形をそろえる。人物は、名前でも ID でも受ける。"""
    shape(doc, "people lines", "turn note", "会話の設計")
    who_is = {**{n: w for w in work.people for n in work.names(w)}, **{w: w for w in work.people}}

    def person(given, where):
        who = who_is.get(given)
        require(who in card["cast"], f"会話の設計：{where}の「{given}」は、この場面にいない")
        return who

    def said(row, key):
        value = row.get(key) or ""
        require(isinstance(value, str), f"会話の設計：{key} は文字列")
        return " ".join(value.split())

    require(isinstance(doc["people"], dict) and isinstance(doc["lines"], list) and len(doc["lines"]) > 1, "会話の設計：people はオブジェクト、lines は2行以上の配列")
    people, rows = {}, []
    for given, row in doc["people"].items():
        shape(row, "", " ".join(FIELDS), f"会話の設計：people.{given}")
        people[person(given, "people")] = {k: said(row, k) for k in FIELDS if said(row, k)}
    for n, row in enumerate(doc["lines"], 1):
        shape(row, "who", "say do act", f"会話の設計：{n}行目")
        line = dict(who=person(row["who"], f"{n}行目"), act=said(row, "act"), say=said(row, "say").strip("「」"), do=said(row, "do"))
        require(line["say"] or line["do"], f"会話の設計：{n}行目に、台詞も動きも無い")
        rows.append({k: v for k, v in line.items() if v})
    turn = doc.get("turn")
    require(turn is None or type(turn) is int and 1 <= turn <= len(rows), "会話の設計：turn は、話が曲がる行の番号")
    return people, rows, turn


def faults(work, card, people, rows):
    """書く役へ渡す所だけを1枚の本文に開き、稿と同じ検査にかける。[(どこの, どの欄, 指摘)]。"""
    body, spans = "", []

    def add(part, where, field):
        nonlocal body
        spans.append((len(body), len(body) + len(part), where, field))
        body += part + "\n"

    for who, row in people.items():
        for field in ("aim", "under") if who == card["pov"] else ("front",):
            if field in row:
                add(f"{work.name(who)}は、{row[field].rstrip('。')}。", who, field)
    for n, row in enumerate(rows):
        if "do" in row:
            add(f"{work.name(row['who'])}は、{row['do'].rstrip('。')}。", n, "do")
        if "say" in row:
            add("「" + row["say"].replace("「", "『").replace("」", "』") + "」", n, "say")
    page, view, lexicon = Page(body), View(work, card, planned(work, card["at"])), Lexicon(work.words)
    at = {p.start: p for p in page.pieces if p.kind == "say"}
    voices = [Voice(at.get(a) or at[a + 1], rows[n]["who"], True, "会話の設計") for a, _, n, field in spans if field == "say" and (a in at or a + 1 in at)]
    found = [*secrets.check(page, view, voices, lexicon), *world.people(page, view, voices), *world.world(page, view, lexicon), *world.brief(page, avoid=card.get("avoid", [])),
             *voice.check(work, voices, view.cast), *lore.check(work, page, voices, view, lexicon)]
    out = {}
    for f in found:
        if f["severity"] != "note" and f["rule"] not in SOFT and f["at"] is not None:
            where, field = next((w, x) for a, b, w, x in spans if a <= f["at"] <= b)
            out.setdefault((where, field), f)
    return [(where, field, f) for (where, field), f in out.items()]


def file(work, card, doc):
    """設計を保存する。検査に触れた所は外す。外す所が多いか、話の曲がる行が落ちたら、理由を付けて作り直しに回す。"""
    require(len(set(card["cast"])) > 1, f"{card['id']} は1人だけの場面。会話の設計は要らない")
    people, rows, turn = read(work, card, doc)
    was, tries, cut, lost = [dict(r) for r in rows], saved(work, card).get("tries", 0) + 1, [], set()
    for where, field, f in faults(work, card, people, rows):
        holder = people[where] if isinstance(where, str) else rows[where]
        name = f"{work.name(where)}の{field}" if isinstance(where, str) else f"{where + 1}行目"
        cut.append(f"{name}「{holder.pop(field)}」：{f['title']}。{f['detail'] or f['quote']}")
        if field == "say":
            holder["open"] = True
            lost.add(where + 1)
    base = dict(scene=card["id"], card=digest(card)[:16], tries=tries)
    if (turn in lost or len(lost) * 3 > len(rows)) and tries <= TRIES:
        save(path(work, card["id"]), dict(base, refused=cut, lines=was))
        require(False, "会話の設計を作り直す：" + "／".join(cut))
    save(path(work, card["id"]), dict(base, people=people, lines=rows, turn=turn, cut=cut))
    return dict(talk=f"plan/talk/{card['id']}.json", 行=len(rows), 外した所=cut or "なし")


def line(work, row, secret=False):
    """1行の見せ方。secret は、作者と設計の役に見せる時だけ。"""
    said = f"「{row['say']}」" if "say" in row else "（ここで言うことは、書き手が決める）" if row.get("open") else ""
    return f"{work.name(row['who'])}{said}" + (f"　{row['do']}" if "do" in row else "") + (f"　〔{row['act']}〕" if secret and "act" in row else "")


def material(work, card):
    """書く役へ渡す素材。ほかの人物の本音と、台詞の狙いは入れない。"""
    doc = ready(work, card)
    if doc is None:
        return []
    game, out = work.config["form"] == "game", ["\n## 会話の素材", ""]
    out += ["先に決めた、台詞と動き。" + ("これを骨にして、1枠の長さに割り、演出と選択肢を足す。" if game else "これは台本ではない。視点人物が見て、考えて、動く地の文で場面を組み、台詞は要る所に置く。"),
            "", "- 順番と言い回しは、変えてよい。足しても、削ってもよい。★は、話が曲がる所なので残す。"]
    out += [] if game else ["- 台詞の後に、その意味を地の文で言い直さない。素材に無い所は、地の文で縮めて済ませてよい。"]
    for who, row in doc["people"].items():
        if who == card["pov"]:
            out += [f"- {work.name(who)}（視点人物）の腹の中：" + "／".join(row[k] for k in ("aim", "under") if k in row)] if {"aim", "under"} & row.keys() else []
        elif "front" in row:
            out.append(f"- {work.name(who)}の、外から見える態度：{row['front']}")
    return [*out, "", *(f"{'★' if n == doc.get('turn') else ''}{n}. {line(work, row)}" for n, row in enumerate(doc["lines"], 1))]


def show(work, card):
    """作者に見せる全体。書く役には渡さない。"""
    doc = saved(work, card)
    require(doc, f"{card['id']} の会話の設計が無い（または、カードが変わって古くなった）")
    title = {"aim": "狙い", "front": "表向き", "under": "本音", "unknown": "相手が知らないこと"}
    return dict(場面=card["id"], 人物={work.name(w): {title[k]: v for k, v in row.items()} for w, row in doc.get("people", {}).items()},
                会話=[f"{'★' if n == doc.get('turn') else ''}{n}. {line(work, row, True)}" for n, row in enumerate(doc["lines"], 1)],
                外した所=doc.get("refused") or doc.get("cut") or "なし", 状態="作り直し" if "refused" in doc else "使える")
