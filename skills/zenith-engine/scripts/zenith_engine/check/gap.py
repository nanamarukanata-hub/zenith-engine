"""情報差の地図。読者と人物が、場面の前後で何を知り、何を知らないか。書く前に、動かない場面を見つける。"""
from ..store.card import changes
from ..store.timeline import place, tag
from ..store.view import View

FIX = {
    "static_scene": "情報・関係・物・伏線のどれも動かない。前後の場面に混ぜるか、動くものを1つ決める。",
    "no_turn": "場面の前後で何が変わるかを turn に書く。",
    "no_clue": "真相を明かす前に、手がかりが1つも置かれていない。前の場面に、見え方だけを置く。",
    "no_cover": "視点人物が知っていて読者に伏せる。隠していることが読者に伝わる見え方（cover）を決める。",
    "late_reveal": "明かす予定を過ぎている。明かすか、予定を直す。",
    "known_reveal": "読者がもう知っている事実を明かしている。驚きではなく、知られた人物の変化で書く。",
    "crowded_cast": "4人以上がいて、行動の無い人物がいる。仕事を渡すか、外す。",
}


def planned(work, before=None):
    """まだ確定していない場面を、カードどおりに起きたとみなして積む。"""
    from ..direct.flow import accepted
    done = accepted(work)
    limit = place(before) if before is not None else None
    return [dict(id=c["id"], at=c["at"], time=c.get("time"), op="plan", changes=changes(c)) for c in work.cards.values()
            if c["id"] not in done and (limit is None or place(c["at"]) < limit) and c.get("branch", work.branch) == work.branch]


def chart(work):
    rows, found = [], []
    clues = {t["fact"]: k for k, t in work.threads.items() if "fact" in t}
    keys = [k for k, f in work.facts.items() if "secret" in f or f.get("known", ["*"]) != ["*"]]

    def note(rule, card, detail=""):
        found.append(dict(rule=rule, scene=card["id"], at=tag(card["at"]), detail=detail, fix=FIX[rule]))

    planted = set()
    for card in work.cards.values():
        view = View(work, card, planned(work, card["at"]))
        planted |= {k for k, t in view.state.threads.items() if t["planted"]}
        delta = changes(card)
        line, used = {}, {k for c in delta for k in c.get("use", [])}
        for key in keys:
            if key not in view.active:
                continue
            people = {w: (w in view.known[key], key in view.after.get(w, ())) for w in view.cast}
            shown = "reader" in view.reveals.get(key, {}).get("to", []) or key in used and "secret" not in work.facts[key]
            reader = (key in view.state.reader, key in view.state.reader or shown)
            line[key] = {"reader": reader, **people}
        rows.append(dict(scene=card["id"], at=tag(card["at"]), pov=card["pov"], know=line))
        if not [c for c in delta if "use" not in c] and not any(r[0] != r[1] for r in (v["reader"] for v in line.values())):
            note("static_scene", card)
        if not card.get("turn"):
            note("no_turn", card)
        for key, r in view.reveals.items():
            if "reader" in r["to"] and "secret" in work.facts[key]:
                if key in view.state.reader:
                    note("known_reveal", card, key)
                elif clues.get(key) not in planted:
                    note("no_clue", card, key)
        for key, mode in view.secrets.items():
            secret = work.facts[key]["secret"]
            if mode == "held" and not secret.get("cover"):
                note("no_cover", card, key)
            if mode in ("hidden", "held") and "reveal" in secret and place(card["at"]) > place(secret["reveal"]):
                note("late_reveal", card, key)
        idle = [w for w in card["cast"] if w != card["pov"] and w not in {b["who"] for b in card["beats"]}]
        if len(card["cast"]) >= 4 and idle:
            note("crowded_cast", card, "・".join(work.name(w) for w in idle))
    return dict(scenes=rows, findings=found, facts={k: work.facts[k]["text"] for k in keys})


def table(work, result):
    """読むための表。○は知っている、●はこの場面で知る、－は知らない。"""
    out = []
    for key, text in result["facts"].items():
        out.append(f"■ {key}：{text}")
        for row in result["scenes"]:
            if key in row["know"]:
                cells = [("読者" if w == "reader" else work.name(w)) + ("○" if a else "●" if b else "－") for w, (a, b) in row["know"][key].items()]
                out.append(f"  {row['scene']}　" + "　".join(cells))
    out += ["", "■ 気になる所"] + [f"  {f['scene']}　{f['rule']}　{f['detail']}　{f['fix']}" for f in result["findings"]] if result["findings"] else []
    return "\n".join(out)
