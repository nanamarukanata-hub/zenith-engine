"""情報差の地図。読者と人物が、場面の前後で何を知り、何を知らないか。書く前に、動かない場面を見つける。"""
from ..store.card import changes
from ..store.memory import Reader
from ..store.timeline import place, tag
from ..store.view import View
from .channel import aside, laid, missed, told

FIX = {
    "static_scene": "情報・関係・物・伏線のどれも動かない。前後の場面に混ぜるか、動くものを1つ決める。",
    "no_turn": "場面の前後で何が変わるかを turn に書く。",
    "smooth": "予想どおりに進むだけ。どれかの行動に、読者の予想がどう外れ、何が悪くなるか（but）を書く。",
    "pushed": "予想が外れた後、視点人物が何も選んでいない。本人が損を承知で動く行動を足す。",
    "no_clue": "真相を明かす前に、手がかりが1つも置かれていない。前の場面に、見え方だけを置く。",
    "no_cover": "視点人物が知っていて読者に伏せる。隠していることが読者に伝わる見え方（cover）を決める。",
    "late_reveal": "明かす予定を過ぎている。明かすか、予定を直す。",
    "known_reveal": "読者がもう知っている事実を明かしている。驚きではなく、知られた人物の変化で書く。",
    "faded_pay": "読者が忘れたころに返している。前の場面の用事の中で一度触れておくか、返す場面の中で思い出させる。",
    "side_only": "本編だけを読む人は、これを知らないまま着く。本編でも一度、台詞か出来事の中で言う。",
    "split_reveal": "本編の外で先に明かしている。知っている人にも知らない人にも通じるよう、驚きは人物に持たせる。",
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

    planted, known, set_up = set(), told(work), laid(work)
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
        wrong = {}
        for key, cells in line.items():
            held = [w for w, (_, after) in cells.items() if not after and (key in view.state.beliefs.get(w, {}) or w in view.misled.get(key, {}).get("to", []))]
            if held:
                wrong[key] = held
        rows.append(dict(scene=card["id"], at=tag(card["at"]), pov=card["pov"], know=line, **({"wrong": wrong} if wrong else {})))
        if not [c for c in delta if "use" not in c] and not any(r[0] != r[1] for r in (v["reader"] for v in line.values())):
            note("static_scene", card)
        if not card.get("turn"):
            note("no_turn", card)
        turns = [n for n, b in enumerate(card["beats"]) if b.get("but")]
        if not turns:
            note("smooth", card)
        elif not any(b["who"] == card["pov"] for b in card["beats"][turns[0] + 1:]):
            note("pushed", card)
        for key, r in view.reveals.items():
            if "reader" in r["to"] and "secret" in work.facts[key]:
                if key in view.state.reader:
                    note("split_reveal" if aside(known[key], view.at) else "known_reveal", card, key)
                elif clues.get(key) not in planted:
                    note("no_clue", card, key)
        for key, mode in view.secrets.items():
            secret = work.facts[key]["secret"]
            if mode == "held" and not secret.get("cover"):
                note("no_cover", card, key)
            if mode in ("hidden", "held") and "reveal" in secret and place(card["at"]) > place(secret["reveal"]):
                note("late_reveal", card, key)
        for key, where in missed(work, card, known):
            if "secret" in work.facts[key]:
                note("side_only", card, f"{key}（{'・'.join(where)} にしか無い）")
        paid = [t["id"] for t in card.get("threads", []) if t["act"] == "pay"]
        mind = Reader(work, card) if paid else None
        for key in paid:
            t = view.state.threads[key]
            where = [p for p in (t["planted"], *t["touched"]) if p]
            memory = mind.recall(where)
            if aside(set_up[key], view.at):
                note("side_only", card, f"伏線 {key}（{'・'.join(aside(set_up[key], view.at))} にしか無い）")
            elif memory and memory[0] <= 1:
                note("faded_pay", card, f"{key}（最後に触れたのは{tag(memory[2])}で、約{memory[1]:,}字前）")
        idle = [w for w in card["cast"] if w != card["pov"] and w not in {b["who"] for b in card["beats"]}]
        if len(card["cast"]) >= 4 and idle:
            note("crowded_cast", card, "・".join(work.name(w) for w in idle))
    return dict(scenes=rows, findings=found, facts={k: work.facts[k]["text"] for k in keys})


def table(work, result):
    """読むための表。○は知っている、●はこの場面で知る、－は知らない、△は間違ったことを信じている。前と同じ場面は、数だけを書く。"""
    seen = {}
    for row in result["scenes"]:
        for key, cells in row["know"].items():
            wrong = row.get("wrong", {}).get(key, [])
            seen.setdefault(key, []).append((row["scene"], {w: "○" if a else "●" if b else "△" if w in wrong else "－" for w, (a, b) in cells.items()}))
    out = []
    for key, text in result["facts"].items():
        out.append(f"■ {key}：{text}")
        last, same = {}, 0
        for scene, marks in seen.get(key, []):
            if all(last.get(w) == m for w, m in marks.items()):
                same += 1
                continue
            if same:
                out.append(f"  （{same}場面、変わらない）")
            out.append(f"  {scene}　" + "　".join(("読者" if w == "reader" else work.name(w)) + m for w, m in marks.items()))
            last.update((w, "○" if m == "●" else m) for w, m in marks.items())
            same = 0
        if same:
            out.append(f"  （{same}場面、変わらない）")
    out += ["", "■ 気になる所"] + [f"  {f['scene']}　{f['rule']}　{f['detail']}　{f['fix']}" for f in result["findings"]] if result["findings"] else []
    return "\n".join(out)
