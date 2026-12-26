"""時間割・証言・思い込みの検査の成績。

    python3 evals/alibi/run.py                 調整用（作品a）
    python3 evals/alibi/run.py --hold          確認用（作品b）も
    python3 evals/alibi/run.py --engine 前の版の scripts   同じ問題を、前の版で（知らない項目は外して渡す）
"""
import argparse
import copy
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
WATCH = ("travel_short two_places dead_moves testimony_off testimony_fits lie_unbroken lie_unaware belief_known belief_open road_mismatch "
         "number_conflict time_conflict rule_conflict actor_unaware speaker_unaware head_hop secret_meaning dead_person absent_person").split()
NEW = dict(card=("until", "by", "mislead"), kinds=("places", "roads", "events", "says"))


def edited(world, edits):
    files = copy.deepcopy(world)
    for name, path, value in edits:
        if not path:
            files[name] = value
            continue
        *way, last = [int(x) if x.isdigit() else x for x in path.split("/")]
        here = files[name]
        for step in way:
            here = here[step]
        if last == "-":
            here.append(value)
        elif value is None:
            here.pop(last, None) if isinstance(here, dict) else here.pop(last)
        else:
            here[last] = value
    return files


def build(files, folder, old):
    from zenith_engine.base import save
    from zenith_engine.store import Work
    for name, doc in files.items():
        if old:
            doc = {k: v for k, v in doc.items() if k not in (NEW["card"] if name.startswith("plan/") else NEW["kinds"])}
        save(folder / name, doc)
    for name in ("drafts", "accepted", "reports"):
        (folder / name).mkdir(exist_ok=True)
    return Work(folder)


def settle(work, card):
    """前の場面を、カードどおりに確定したことにする。"""
    from zenith_engine.store.card import changes
    from zenith_engine.store.timeline import place
    for c in work.cards.values():
        if place(c["at"]) < place(card["at"]):
            work.journal.add("import", c["id"], at=list(place(c["at"])), time=c.get("time"), branch=work.branch, changes=changes(c))


def draft(lines, work, game, scene):
    name = lambda w: work.name(w)  # noqa: E731
    if game:
        return f"== {scene}\n" + "\n".join(f"{name(w)}「{x}」" if w else x for w, x in lines) + "\n部屋を出る。\n=> END 終わり\n"
    return "\n".join(f"「{x}」と、{name(w)}は言った。" if w else "　" + x for w, x in lines) + "\n　部屋を出た。\n"


def run(case, worlds, game, old):
    """→ 鳴った規則の並び"""
    from zenith_engine.check import gap, inspect
    from zenith_engine.store.view import View
    files = edited(worlds[case["world"]], case["edits"])
    if game:
        files["zenith.json"]["form"] = "game"
    with tempfile.TemporaryDirectory() as box:
        work = build(files, Path(box), old)
        if "lines" in case:
            card = work.card(case["scene"])
            settle(work, card)
            return [f["rule"] for f in inspect(work, card, draft(case["lines"], work, game, case["scene"]))["findings"] if f["rule"] in WATCH]
        if old:
            return [f["rule"] for f in gap.chart(work)["findings"] if f["rule"] in WATCH] + [p["rule"] for c in work.cards.values() for p in View(work, c, gap.planned(work, c["at"])).problems]
        from zenith_engine.check import alibi
        return [f["rule"] for f in alibi.report(work)["findings"]]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--engine", default=str(ROOT / "skills/zenith-engine/scripts"))
    p.add_argument("--hold", action="store_true")
    p.add_argument("--quiet", action="store_true")
    a = p.parse_args()
    sys.path.insert(0, a.engine)
    doc = json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8"))
    old = not (Path(a.engine) / "zenith_engine/store/hours.py").is_file()
    out = {}
    for world in "ab" if a.hold else "a":
        for game in (False, True):
            cases = [c for c in doc["cases"] if c["world"] == world and ("lines" in c or not game)]
            for kind, mine in (("設計図", [c for c in cases if "lines" not in c]), ("本文", [c for c in cases if "lines" in c])):
                if not mine:
                    continue
                hit = n = wrong = clean = 0
                for c in mine:
                    rules = run(c, doc["worlds"], game, old)
                    ok = c["want"] in rules if c["want"] else not rules
                    n, clean, hit, wrong = n + bool(c["want"]), clean + (not c["want"]), hit + (bool(c["want"]) and ok), wrong + (not c["want"] and not ok)
                    if not ok and not a.quiet:
                        print(f"  {'見逃し' if c['want'] else '誤報　'} {c['id']}{' 台本' if game else ''}  {c['want'] or ''} {rules} {c['why']} {c.get('lines', '')}")
                name = f"{'調整用' if world == 'a' else '確認用'} {'台本の' if game else ''}{kind}"
                out[name] = [hit, n, wrong, clean]
                print(f"{name:<12} 検出 {hit}/{n}  正しい物での誤報 {wrong}/{clean}")
    return out


if __name__ == "__main__":
    main()
