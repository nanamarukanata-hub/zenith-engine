"""構成の検査の成績。

    python3 evals/arc/run.py            調整用（作品a）
    python3 evals/arc/run.py --hold     確認用（作品b）も
検出は、鳴るべき物が鳴った数。余計は、壊した計画で、ほかに鳴った数。誤報は、正しい計画で鳴った件数。
"""
import json
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "skills/zenith-engine/scripts"))


def run(case):
    from zenith_engine.base import save
    from zenith_engine.check.arc import Arc, inspect
    from zenith_engine.store import Work, create
    with tempfile.TemporaryDirectory() as box:
        root = create(Path(box) / "w", "見本", case["form"])
        save(root / "arc.json", case["plan"])
        return [f"{f['rule']}:{f['point']}" for f in inspect(Arc(Work(root)))["findings"]]


def main(hold=False, quiet=False):
    cases, out = json.loads((HERE / "cases.json").read_text(encoding="utf-8")), {}
    for world in "ab" if hold else "a":
        hit = n = more = wrong = clean = 0
        for c in (c for c in cases if c["world"] == world):
            got = run(c)
            n, hit = n + len(c["want"]), hit + len(set(c["want"]) & set(got))
            more += len(set(got) - set(c["want"])) if c["want"] else 0
            clean, wrong = clean + (not c["want"]), wrong + (not c["want"] and bool(got))
            if set(got) != set(c["want"]) and not quiet:
                print(f"  {c['id']} {c['why']}　鳴るべき {c['want']}　鳴った {got}")
        out[world] = [hit, n, more, wrong, clean]
        print(f"{'調整用' if world == 'a' else '確認用'}  検出 {hit}/{n}  余計 {more}  正しい計画での誤報 {wrong}/{clean}")
    return out


if __name__ == "__main__":
    main("--hold" in sys.argv, "--quiet" in sys.argv)
