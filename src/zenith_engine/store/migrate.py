"""1.x のファイルを、作品フォルダへ移す。元のファイルは変えない。"""
from pathlib import Path
import re

from ..base import ZenithError, load, require, save
from .work import Work, create


def slug(value, fallback):
    s = re.sub(r"[^A-Za-z0-9_.-]", "-", value).strip("-")[:48]
    return s or fallback


def kind(doc):
    keys = doc.keys() if isinstance(doc, dict) else set()
    if {"beats", "facts", "cast", "confirmed"} <= keys:
        return "scene"
    if {"threads", "now"} <= keys:
        return "threads"
    if {"events", "branch"} <= keys:
        return "chronicle"
    if {"turns", "series"} <= keys:
        return "turns"
    if {"nodes", "start"} <= keys:
        return "script"
    raise ZenithError("1.x の scene・threads・chronicle・turns・script のどれでもない")


def convert(files, out):
    docs = {}
    for path in files:
        doc = load(path)
        name = kind(doc)
        require(name not in docs, f"{name} のファイルが2つある。1作品ずつ移す")
        docs[name] = (Path(path), doc)
    require("scene" in docs, "scene.json が要る（人物・事実・場面のもと）")
    scene = docs["scene"][1]
    branch = scene["branch"] if scene["branch"] != "main" else None
    config = dict(style=scene["style"], length=None if "script" in docs else scene["length"], clocks=scene["scope"] or None, strict=scene.get("strict", True),
                  start_after=scene["confirmed"] or None,
                  branches={branch: {"from": "main", "at": [0, 0]}} if branch else None, branch=branch or "main",
                  person="first" if "一人称" in scene["style"] else "third",
                  form="game" if "script" in docs else "novel")
    root = create(out, scene["series"], **config)
    moved, notes = [], []
    people = {who: {"name": p["name"], "calls": p.get("address", {}), "voice": p["voice"], "want": p["aim"], "limit": p["boundary"],
                    "avoid": p.get("avoid", [])} for who, p in scene["cast"].items()}
    facts, slots = [], {}
    for f in scene["facts"]:
        row = {"id": f["id"], "text": f["value"], "known": f["known"], "key": f["key"], "work": f["work"]}
        if f["layer"] == "if":
            row.update(layer="if", branch=f["branch"])
        elif f["layer"] == "canon":
            row.update(layer="canon")
        else:
            row.update(branch=f["branch"])
        for edge in ("from", "until"):
            if edge in f:
                row[edge] = f[edge]
        row["sources"] = f["refs"]
        if f.get("seal"):
            row["secret"] = {"words": f["seal"]}
        slots.setdefault(f"{f['work']}/{f['key']}", []).append(f["id"])
        facts.append(row)
    sources = {k: dict(v) for k, v in scene["sources"].items()}
    save(root / "canon/people.json", {"people": people,
                                      "stock": {k: {"name": k, "count": n} for k, n in scene["stock"].items()}})
    save(root / "canon/facts.json", {"facts": facts, "sources": sources})
    work = Work(root)
    from .view import resolve
    card = {"id": f"c{scene['episode']:02d}s1", "at": [scene["episode"], 1], "pov": scene["pov"], "cast": list(scene["cast"]),
            "goal": scene["goal"], "stop": scene["stop"], "beats": [], "avoid": scene["avoid"]}
    active, _, _ = resolve(work, (scene["episode"], 1))

    def pick(slot):
        return next((k for k in slots.get(slot, []) if k in active), slots.get(slot, [None])[0])

    card["use"] = [pick(s) for s in scene["required"] if pick(s)]
    for b in scene["beats"]:
        row = {"id": b["id"], "who": b["actor"], "do": b["action"]}
        for old, new in (("marker", "mark"), ("after", "after"), ("spend", "spend"), ("gain", "gain")):
            if b.get(old):
                row[new] = b[old]
        if b.get("requires"):
            row["needs"] = [pick(s) for s in b["requires"] if pick(s)]
        card["beats"].append(row)
    save(root / f"plan/{card['id']}.json", card)
    moved.append("scene")
    if "threads" in docs:
        rows = []
        for t in docs["threads"][1]["threads"]:
            row = {k: t[k] for k in ("id", "kind", "text", "word", "due", "planted", "touched", "paid", "dropped") if k in t}
            rows.append(row)
        save(root / "canon/threads.json", {"threads": rows})
        moved.append("threads")
    work = Work(root)
    if "chronicle" in docs:
        order = {}
        for e in docs["chronicle"][1]["events"]:
            if e["status"] != "approved" or e["branch"] != docs["chronicle"][1]["branch"]:
                notes.append(f"出来事 {e['id']} は未承認か別の分岐なので移していない")
                continue
            order[e["episode"]] = order.get(e["episode"], 0) + 1
            rows = [{"set": slot, "to": value, **({"was": e["expect"][slot]} if slot in e.get("expect", {}) else {})}
                    for slot, value in e.get("change", {}).items()]
            work.journal.add("import", e["id"], at=[e["episode"], order[e["episode"]]], branch=work.branch, changes=rows, note=e["evidence"])
        moved.append("chronicle")
    if "turns" in docs:
        for i, t in enumerate(docs["turns"][1]["turns"], 1):
            if t["status"] == "approved":
                used = sorted({pick(s) for s in t["slots"] if pick(s)})
                work.journal.add("import", t["id"], at=[t["episode"], 100 + i], branch=work.branch, changes=[{"use": used}] if used else [])
        moved.append("turns")
    if "script" in docs:
        from ..script import from_v1, write
        from .commit import put
        path = put(Work(root), card["id"], write(from_v1(docs["script"][1], {k: p["name"] for k, p in people.items()}, card["id"])))
        notes.append(f"台本は、場面 {card['id']} の稿 {path.name} にした。台詞には固定の番号を振った")
        moved.append("script")
    require(Work(root).cards, "場面カードを移せなかった")
    return dict(root=str(root), moved=moved, scene=card["id"], notes=notes)
