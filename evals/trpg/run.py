"""卓の設定の検査の成績。

    python3 evals/trpg/run.py            調整用（作品a）
    python3 evals/trpg/run.py --hold     確認用（作品b）も
"""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "skills/zenith-engine/scripts"))
SPEC = importlib.util.spec_from_file_location("alibi_bench", ROOT / "evals/alibi/run.py")
base = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(base)


def run(case, worlds):
    from zenith_engine.trpg.check import inspect
    from zenith_engine.trpg.table import Table
    with tempfile.TemporaryDirectory() as box:
        return [(f["rule"], f["detail"]) for f in inspect(Table(base.build(base.edited(worlds[case["world"]], case["edits"]), Path(box), False)))["findings"]]


def main(hold=False, quiet=False):
    doc, out = json.loads((HERE / "cases.json").read_text(encoding="utf-8")), {}
    for world in "ab" if hold else "a":
        hit = n = wrong = clean = 0
        for c in (c for c in doc["cases"] if c["world"] == world):
            got = run(c, doc["worlds"])
            ok = c["want"] in [r for r, _ in got] if c["want"] else not got
            n, clean, hit, wrong = n + bool(c["want"]), clean + (not c["want"]), hit + (bool(c["want"]) and ok), wrong + (not c["want"] and not ok)
            if not ok and not quiet:
                print(f"  {'見逃し' if c['want'] else '誤報　'} {c['id']}  {c['want'] or ''} {got}  {c['why']}")
        out[world] = [hit, n, wrong, clean]
        print(f"{'調整用' if world == 'a' else '確認用'}  検出 {hit}/{n}  正しい物での誤報 {wrong}/{clean}")
    return out


if __name__ == "__main__":
    main("--hold" in sys.argv, "--quiet" in sys.argv)
