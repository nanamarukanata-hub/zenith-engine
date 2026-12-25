"""検定稿で、機械検査の検出率と誤報率を測る。確認用（holdout）は件数だけを出し、中身は --reveal まで見せない。

    python evals/bench/run.py            表で出す
    python evals/bench/run.py --json     結果を JSON で出す
"""
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "skills/zenith-engine/scripts"))
from zenith_engine.check import inspect  # noqa: E402
from zenith_engine.recall.index import of_work  # noqa: E402
from zenith_engine.store import Work  # noqa: E402

# 欠陥の種類 → 当たりとみなす規則
WANT = {
    "secret_literal": "secret_word speaker_unaware", "secret_reading": "secret_reading", "secret_split": "secret_split secret_near secret_meaning secret_word",
    "secret_paraphrase": "secret_meaning secret_word", "speaker_leak": "speaker_unaware secret_word", "beat_missing": "beat_missing",
    "beat_denied": "beat_denied beat_missing", "beat_order": "beat_order", "beat_tried": "beat_tried beat_denied", "stock_over": "stock_mismatch",
    "look_conflict": "look_conflict", "injury_conflict": "side_conflict", "absent_person": "absent_person", "time_conflict": "time_conflict",
    "call_swap": "call_mismatch call_unknown", "self_swap": "self_mismatch", "head_hop": "head_hop", "past_stop": "past_stop", "person_switch": "person",
    "dead_person": "dead_person", "number_conflict": "number_conflict", "rule_conflict": "rule_conflict", "new_fact": "new_relation", "flag_conflict": "rule_conflict number_conflict",
}


def case_text(case):
    body = (HERE / f"drafts/{case['scene']}.txt").read_text(encoding="utf-8")
    for old, new in case["edits"]:
        assert body.count(old) == 1, case["id"]
        body = body.replace(old, new)
    return body


def measure():
    work = Work(HERE / "work")
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))["cases"]
    out, rows, start = {}, [], time.perf_counter()
    for case in cases:
        found = inspect(work, work.card(case["scene"]), case_text(case))["findings"]
        rules = [f["rule"] for f in found if f["severity"] != "note"]
        errors = [f["rule"] for f in found if f["severity"] == "error"]
        bad = case["kind"] != "clean"
        rows.append(dict(id=case["id"], split=case["split"], kind=case["kind"], rules=rules,
                         hit=bool(set(rules) & set(WANT[case["kind"]].split())) if bad else None, false_error=errors if not bad else [], false_warn=[r for r in rules if r not in errors] if not bad else []))
    for split in ("dev", "holdout"):
        bad = [r for r in rows if r["split"] == split and r["hit"] is not None]
        good = [r for r in rows if r["split"] == split and r["hit"] is None]
        out[split] = dict(caught=sum(r["hit"] for r in bad), of=len(bad), false_errors=sum(bool(r["false_error"]) for r in good),
                          false_warnings=sum(bool(r["false_warn"]) for r in good), clean=len(good))
    index, hit = of_work(work), {"dev": 0, "holdout": 0}
    for q in json.loads((HERE / "recall.json").read_text(encoding="utf-8"))["questions"]:
        hit[q["split"]] += q["want"] in [k for k, _ in index.search(q["q"], 10)]
    out["recall@10"] = hit
    out["seconds"] = round(time.perf_counter() - start, 2)
    return out, rows


if __name__ == "__main__":
    result, rows = measure()
    if "--json" in sys.argv:
        print(json.dumps(result, ensure_ascii=False, indent=1))
        raise SystemExit
    for r in rows:
        if r["split"] == "dev" or "--reveal" in sys.argv:
            if r["hit"] is False or r["false_error"] or r["false_warn"]:
                print("見逃し" if r["hit"] is False else "誤報", r["id"], r["rules"])
    for split in ("dev", "holdout"):
        r = result[split]
        print(f"{split}：検出 {r['caught']}/{r['of']}　正常稿への誤り {r['false_errors']}/{r['clean']}　正常稿への警告 {r['false_warnings']}/{r['clean']}")
    print("想起", result["recall@10"], "所要", result["seconds"], "秒")
