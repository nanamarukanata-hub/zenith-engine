"""確かめる役の検定。機械検査が見逃した欠陥稿と正常稿を実モデルに照合させ、エンジンの判定までを通して測る。

    python evals/bench/verifier.py run --split holdout --out 結果のフォルダ [--model sonnet] [--batch 7]
    python evals/bench/verifier.py score --split holdout --out 結果のフォルダ

run は、7本につき1回 Claude を呼ぶ（利用者の枠を使う）。結果は verifier-result.json に残してある。
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path

from run import HERE, WANT, case_text, measure
from zenith_engine.check import claims
from zenith_engine.connect.models import claude
from zenith_engine.direct import tickets
from zenith_engine.direct.extract import document
from zenith_engine.store import Work

# 照合の側で当たりとみなす規則。どの稿にも出る new_fact（提案の候補）は数えない。
EXTRA = {"stock_over": "stock_mismatch", "flag_conflict": "fact_conflict", "rule_conflict": "fact_conflict", "speaker_leak": "speaker_unaware secret_meaning",
         "new_fact": "fact_conflict state_conflict", "call_swap": "voice_conflict", "self_swap": "voice_conflict", "look_conflict": "state_conflict",
         "injury_conflict": "state_conflict", "number_conflict": "fact_conflict", "absent_person": "fact_conflict state_conflict", "dead_person": "fact_conflict",
         **{f"secret_{k}": "secret_meaning" for k in ("literal", "reading", "split", "paraphrase")}}
FORM = """
## 出力

次の形の JSON だけを返す。前後に何も書かない。

{"drafts": [{"draft": "…", "answers": [{"id": "beat:…", "answer": "done", "quote": "…"}, {"id": "stock:…", "value": 1, "quote": "…"}, {"id": "new", "items": [{"text": "…", "quote": "…"}]}]}]}
"""


def load(split):
    cases = {c["id"]: c for c in json.loads((HERE / "cases.json").read_text(encoding="utf-8"))["cases"]}
    rows = [r for r in measure()[1] if r["split"] == split]
    ids = [r["id"] for r in rows if r["hit"] is False] + [r["id"] for r in rows if r["hit"] is None][:: 5 if split == "dev" else 1]
    return cases, rows, sorted(ids, key=lambda i: hashlib.sha1(i.encode()).hexdigest())


def bundle(work, cases, batch):
    """何本かをまとめて聞く。1本ずつ聞く本番より、少し厳しい条件になる。"""
    parts = []
    for i in batch:
        case = cases[i]
        body = case_text(case)
        head, rest = tickets.verifier(work, work.card(case["scene"]), body).split("## 質問", 1)
        parts.append((head, rest.split("## 出力", 1)[0], claims.sheet(work, work.card(case["scene"]), body)["draft"]))
    out = parts[0][0] + f"\n稿は {len(parts)} 本ある。互いに無関係な別々の稿なので、1本ずつ、その稿の質問だけに、その稿の本文だけで答える。正常な稿も混ざっている。\n"
    return out + "".join(f"\n\n# 稿{n}（draft={sha}）\n\n## 質問{ask}" for n, (_, ask, sha) in enumerate(parts, 1)) + FORM


def score(split, folder):
    cases, rows, ids = load(split)
    work, answers = Work(HERE / "work"), {}
    for path in sorted(folder.glob(f"{split}-*.json")):
        answers.update({r["draft"]: r for r in document(json.loads(path.read_text(encoding="utf-8"))["text"])["drafts"]})
    caught, wrong, warned, lost = sum(r["hit"] is True for r in rows), 0, 0, []
    for i in ids:
        case = cases[i]
        card, body = work.card(case["scene"]), case_text(case)
        given = answers.get(claims.sheet(work, card, body)["draft"])
        found = claims.judge(work, card, body, given)["findings"] if given else []
        rules = {f["rule"] for f in found if f["severity"] != "note"}
        if case["kind"] == "clean":
            wrong += any(f["severity"] == "error" for f in found)
            warned += any(f["severity"] == "warn" for f in found)
        elif rules & set(f"{WANT[case['kind']]} {EXTRA.get(case['kind'], '')}".split()):
            caught += 1
        else:
            lost.append(case["kind"])
    bad = sum(r["hit"] is not None for r in rows)
    return dict(split=split, machine=sum(r["hit"] is True for r in rows), with_verifier=caught, of=bad, clean=sum(cases[i]["kind"] == "clean" for i in ids),
                false_errors=wrong, false_warnings=warned, missed=lost)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("do", choices=["run", "score"])
    p.add_argument("--split", choices=["dev", "holdout"], default="holdout")
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--model", default="sonnet")
    p.add_argument("--batch", type=int, default=7)
    a = p.parse_args()
    if a.do == "run":
        a.out.mkdir(parents=True, exist_ok=True)
        cases, _, ids = load(a.split)
        work = Work(HERE / "work")
        batches = [ids[i:i + a.batch] for i in range(0, len(ids), a.batch)]
        with ThreadPoolExecutor(3) as pool:
            for n, answer in enumerate(pool.map(lambda b: claude(bundle(work, cases, b), a.model, "medium"), batches)):
                (a.out / f"{a.split}-{n}.json").write_text(json.dumps(answer, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(score(a.split, a.out), ensure_ascii=False))


if __name__ == "__main__":
    main()
