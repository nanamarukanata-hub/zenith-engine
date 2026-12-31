"""伏線・約束・問いの台帳。置いた物を返したかを、読む順で調べる。"""
from ..base import norm, read_text
from .memory import Reader
from .state import fold
from .timeline import place, upto

FIX = {
    "unpaid": "完結した作品に、返していない伏線が残っている。返すか、drop で理由を残す。",
    "overdue": "返す章を決め直すか、次の章で返す。",
    "forgotten": "筋の用事の中で一度触れるか、早めに返す。",
    "sudden": "もっと前の章に、別の用事を持たせて置く。",
    "thin_clue": "返す前に、違う顔でもう一度出す。",
    "crowded": "小さいものから、前の章で返しておく。",
    "not_on_page": "台帳では触れたことになっているが、本文に語が無い。本文か台帳を直す。",
}


def audit(work, at=None, gap=5, complete=False):
    state = fold(work, at)
    at = place(at) if at is not None else None
    now = state.at if at is not None else max([place(r["at"]) for r in work.journal.live(work.lineage())], default=(0, 0))
    found, payoffs, waiting, memory, mind = [], {}, [], {}, Reader(work, dict(at=list(at)) if at is not None else None)
    pages = {place(r["at"]): r["id"] for r in work.journal.live(work.lineage()) if r.get("draft")}

    def note(rule, key, where, severity="warn"):
        found.append(dict(rule=rule, thread=key, at=list(where), severity=severity, fix=FIX[rule]))

    held = {}           # 場面 → 比べる形にした確定稿。同じ場面の伏線ごとに、読み直さない

    def on_page(word, where):
        if where not in held:
            path = work.root / "accepted" / f"{pages[where]}.txt" if where in pages else None
            held[where] = norm(read_text(path)) if path and path.is_file() else None
        return held[where] is None or norm(word) in held[where]

    for key, t in work.threads.items():
        s = state.threads[key]
        planted, paid = s["planted"], s["paid"]
        if planted is None or planted > now:
            continue
        touched = sorted(v for v in s["touched"] if v <= now)
        if "word" in t:
            for where in sorted({planted, *touched, *([paid] if paid else [])}):
                if not on_page(t["word"], where):
                    note("not_on_page", key, where, "error")
        if paid and paid <= now:
            payoffs.setdefault(paid[0], []).append(key)
            if t["kind"] == "clue":
                if paid[0] - planted[0] <= 1 and not touched:
                    note("sudden", key, paid)
                elif not [v for v in touched if planted < v < paid]:
                    note("thin_clue", key, paid)
            continue
        if s["dropped"]:
            continue
        waiting.append(key)
        if complete:
            note("unpaid", key, now, "error")
            continue
        if "due" in t and upto(t["due"]) < now:
            note("overdue", key, place(t["due"]))
        last = max([planted, *touched])
        known = mind.recall([planted, *touched])
        memory[key] = known[:2] if known else (5, 0)
        if now[0] - last[0] > gap or memory[key][0] <= 1:
            note("forgotten", key, last)
    for chapter, keys in sorted(payoffs.items()):
        if len(keys) > 3:
            note("crowded", "、".join(keys), (chapter, 0))
    return dict(now=list(now), waiting=waiting, memory=memory, findings=found)
