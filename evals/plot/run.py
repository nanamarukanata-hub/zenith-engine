"""筋の案の検査の成績。鳴るべき傷が鳴ったか、正しい案で鳴らないか。面白さは測らない。

    python3 evals/plot/run.py
"""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "skills/zenith-engine/scripts"))


def run(case, others, obvious):
    """比べる相手の3案と一緒に渡し、その案への指摘だけを見る。"""
    from zenith_engine.plot import book
    doc = dict(obvious=obvious, plans=[dict(p, id=f"o{n}") for n, p in enumerate(others)] + [dict(case["plan"], id="x")])
    return sorted({f["rule"] for f in book.inspect(doc)["x"]})


def main(quiet=False):
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    good = {c["id"]: c["plan"] for c in cases if c["world"] == "good"}
    obvious = ["幼い妹が真犯人だった", "すべて夢の中の出来事だった", "隕石を二人の合体魔法で砕く"]
    hit = n = more = wrong = 0
    for c in cases:
        rest = [p for k, p in good.items() if k != c["id"].split("-")[0]][:3]
        got = run(c, rest, obvious)
        n, hit = n + len(c["want"]), hit + len(set(c["want"]) & set(got))
        extra = set(got) - set(c["want"])
        more, wrong = more + (len(extra) if c["want"] else 0), wrong + (not c["want"] and bool(got))
        if set(got) != set(c["want"]) and not quiet:
            print(f"  {c['id']} {c['why']}　鳴るべき {c['want']}　鳴った {got}")
    print(f"検出 {hit}/{n}  余計 {more}  正しい案での誤報 {wrong}/{len(good)}")
    return hit, n, more, wrong


if __name__ == "__main__":
    main()
