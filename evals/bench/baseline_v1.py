"""1.7.0 baseline on the same bench. Runs the frozen 1.7.0 copy; usage: base_v1.py BASE_DIR REPO_DIR"""
import json, sys, re, time
from pathlib import Path
base, repo = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(base / "src"))
from zenith_novel import review, recall, prose
B = repo / "evals/bench"
J = lambda p: json.loads((B / p).read_text(encoding="utf-8"))
people, facts, lore = J("work/canon/people.json"), J("work/canon/facts.json"), J("work/canon/lore.json")
KN = {f["id"]: f for f in facts["facts"]}
def scene(card, pool):
    cast = {k: v for k, v in people["people"].items() if k in card["cast"]}
    ch, sc = card["at"]
    return dict(schema=1, series="b", branch="main", episode=ch, confirmed=ch - 1, strict=False, scope={"w": ch}, pov=card["pov"],
        goal="場面", stop="終点", balance="balanced", style="三人称", length=[400, 1500], avoid=[], required=["w/" + i for i in card.get("use", [])],
        cast={k: dict(name=v["short"], voice=v["voice"], aim=v["want"], boundary=v["limit"], avoid=v.get("avoid", []), address={a: b for a, b in v.get("calls", {}).items() if a in cast}) for k, v in cast.items()},
        sources={"A": dict(kind="official", origin="作者", locator="設定")},
        facts=[dict(id=f["id"], work="w", key=f["id"], **{"from": 0}, layer="canon", value=f["text"], refs=["A"],
                    known=[k for k in f.get("known", ["*"]) if k == "*" or k in cast] or [], seal=f.get("secret", {}).get("words", [])) for f in pool],
        stock={"flare": 2}, beats=[dict(id=b["id"], actor=b["who"], action=b["do"], marker=b["mark"], after=b.get("after", []), spend=b.get("spend", {})) for b in card["beats"]])
cards = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (B / "work/plan").glob("*.json")}
docs = {k: scene(c, facts["facts"]) for k, c in cards.items()}
HIT = {"secret_literal": ["sealed_literal"], "secret_reading": ["sealed_literal"], "secret_split": ["sealed_literal"], "secret_paraphrase": ["sealed_literal"],
       "speaker_leak": ["sealed_literal", "speaker_knowledge"], "beat_missing": ["marker"], "beat_denied": ["marker"], "beat_order": ["marker"], "beat_tried": ["marker"],
       "self_swap": ["voice"], "person_switch": ["person"], "past_stop": ["length"]}
def run(card, text):
    r = review.inspect(docs[card], text)
    return [e.split(":")[0] for e in r["errors"]] + [f.split(":")[0] for f in r["review"]] + [e["rule"] for e in prose.brief(text, "third")]
def measure():
    clean = {k: set(run(k, (B / f"drafts/{k}.txt").read_text(encoding="utf-8"))) for k in cards}
    res = {}
    for c in J("cases.json")["cases"]:
        text = (B / f"drafts/{c['scene']}.txt").read_text(encoding="utf-8")
        for a, b in c["edits"]: text = text.replace(a, b)
        got = set(run(c["scene"], text)); hard = got & {"sealed_literal", "marker", "length", "person", "voice", "speaker_knowledge"}
        res[c["id"]] = bool(got & set(HIT.get(c["kind"], []))) if c["kind"] != "clean" else bool(hard)
    out = {}
    for s in ("dev", "holdout"):
        bad = [c for c in J("cases.json")["cases"] if c["split"] == s and c["kind"] != "clean"]
        good = [c for c in J("cases.json")["cases"] if c["split"] == s and c["kind"] == "clean"]
        out[s] = dict(caught=sum(res[c["id"]] for c in bad), of=len(bad), false_alarm=sum(res[c["id"]] for c in good), clean=len(good), which=[c["kind"] for c in bad if res[c["id"]]])
    big = scene(dict(cards["c03s1"], use=[]), facts["facts"] + lore["facts"])
    for flags in ({}, {"related": True, "vector": True}):
        hit = {"dev": 0, "holdout": 0}
        for q in J("recall.json")["questions"]:
            p = recall.pack(big, " ".join(re.split(r"[のがはをにで]", q["q"])) if not flags else q["q"], 10**6, **flags)["prompt"]
            ids = re.findall(r'^\["w/([a-z_]+)"', p, re.M)[:10]
            hit[q["split"]] += q["want"] in ids
        out["recall@10" + ("+related+vector" if flags else "")] = hit
    out["style_on_clean"] = {k: sorted(f["rule"] for f in prose.lint((B / f"drafts/{k}.txt").read_text(encoding="utf-8"))) for k in cards}
    return out
a, b = measure(), measure()
assert a == b
print(json.dumps(a, ensure_ascii=False, indent=1))
