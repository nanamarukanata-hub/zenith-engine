"""書く力の検査を測る。

    python evals/craft/run.py          話をまたぐ癖：仕込み30件の検出、傷の無い連作、人の書いた連載（調整用5作）で鳴る割合
                                       会話の設計：漏れや食い違いの仕込み24件を、書く役へ渡す前に外せるか
    python evals/craft/run.py --all    確認用5作の割合も出す（境を決め終えてから使う）

人の連載は公有の10作（serials.json）。癖は人にもあるので、鳴った物がすべて誤りではない。鳴りすぎないことだけを見る。
"""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "skills/zenith-engine/scripts"), str(HERE)]
import serials  # noqa: E402
from zenith_engine.check import habit  # noqa: E402
from zenith_engine.direct import talk  # noqa: E402
from zenith_engine.store import Work  # noqa: E402

RULES = ("closing", "opening", "simile", "gesture", "phrase")


def planted():
    doc = json.loads((HERE / "habit.json").read_text(encoding="utf-8"))
    order = list(doc["scenes"])

    def hits(scenes, upto):
        row = [habit.trace(scenes[k], k, doc["names"]) for k in order[:order.index(upto) + 1]]
        return [f[0] for f in habit.compare(row[-1], row[:-1])]

    clean = {k: hits(doc["scenes"], k) for k in order}
    out = []
    for c in doc["cases"]:
        scenes = dict(doc["scenes"])
        for k, old, new in c["edits"]:
            assert scenes[k].count(old) == 1, (c["id"], old)
            scenes[k] = scenes[k].replace(old, new)
        found = hits(scenes, c["target"])
        out.append(dict(id=c["id"], rule=c["rule"], hit="habit_" + c["rule"] in found, extra=[f for f in found if f != "habit_" + c["rule"]]))
    return clean, out


def talks():
    """会話の設計から、外された所。→（傷の無い設計の結果, 仕込みの結果）"""
    doc, work = json.loads((HERE / "talk.json").read_text(encoding="utf-8")), Work(HERE.parent / "bench/work")

    def cut(scene, design):
        card = work.card(scene)
        people, rows, _ = talk.read(work, card, deepcopy(design))
        return {("people" if isinstance(where, str) else "lines", where, field): f["rule"] for where, field, f in talk.faults(work, card, people, rows)}

    clean, out = {k: cut(k, d) for k, d in doc["designs"].items()}, []
    for c in doc["cases"]:
        design = deepcopy(doc["designs"][c["scene"]])
        kind, where, field = c["at"]
        design[kind][where][field] = c["to"]
        found = cut(c["scene"], design)
        out.append(dict(id=c["id"], kind=c["kind"], hit=(kind, where, field) in found, extra=[v for k, v in found.items() if k != (kind, where, field)]))
    return clean, out


def human(split):
    """人の連載で、規則ごとに鳴った場面の数。"""
    rows = []
    for w in serials.works(split):
        ts = [habit.trace(e, str(n), w["names"]) for n, e in enumerate(serials.episodes(w), 1)]
        rows.append((w["title"], len(ts), Counter(r for i, t in enumerate(ts) for r in {f[0] for f in habit.compare(t, ts[:i])})))
    return rows


if __name__ == "__main__":
    start = time.perf_counter()
    clean, out = planted()
    print(f"仕込み：検出 {sum(r['hit'] for r in out)}/{len(out)}　（" + "　".join(f"{k} {sum(r['hit'] for r in out if r['rule'] == k)}/{sum(r['rule'] == k for r in out)}" for k in RULES) + f"）　傷の無い連作で {sum(map(len, clean.values()))}回／{len(clean)}場面")
    for r in out:
        if not r["hit"] or r["extra"]:
            print("  ", "見逃し" if not r["hit"] else "余分", r["id"], r["extra"])
    for k, v in clean.items():
        if v:
            print("   誤報", k, v)
    clean, out = talks()
    print(f"会話の設計：外せた仕込み {sum(r['hit'] for r in out)}/{len(out)}　傷の無い設計で外した所 {sum(map(len, clean.values()))}／{len(clean)}場面")
    for r in out:
        if not r["hit"] or r["extra"]:
            print("  ", "見逃し" if not r["hit"] else "余分", r["id"], r["kind"], r["extra"])
    for split in ("dev", "holdout") if "--all" in sys.argv else ("dev",):
        rows = human(split)
        size = sum(n for _, n, _ in rows)
        total = sum((c for *_, c in rows), Counter())
        print(f"人の連載（{split}・{len(rows)}作{size}場面）：" + "　".join(f"{k} {total['habit_' + k] / size:.1%}" for k in RULES))
        if split == "dev":
            for title, n, c in rows:
                print(f"   {title} {n}場面", {k.removeprefix("habit_"): v for k, v in c.items()})
    print("所要", round(time.perf_counter() - start, 1), "秒")
