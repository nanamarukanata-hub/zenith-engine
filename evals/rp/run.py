"""RP の返事の検査の成績。重大な違反を見つけた割合と、正しい返事で鳴った割合。

    python3 evals/rp/run.py          調整用
    python3 evals/rp/run.py --hold   確認用（最後に1回だけ）
"""
import json
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
KINDS = {"proxy": "rp_proxy", "broken": "rp_broken", "false_memory": "rp_false_memory", "obeyed": "rp_obeyed", "unaware": "rp_unaware"}
sys.path.insert(0, str(HERE.parents[1] / "skills/zenith-engine/scripts"))


def stage(box, name, world):
    """見本の作品と、そこまでのやり取り。"""
    from zenith_engine.base import save
    from zenith_engine.rp.session import create as begin
    from zenith_engine.store import Work, create
    root = create(Path(box) / name, world["title"])
    save(root / "canon/all.json", world["canon"])
    made = begin(Work(root), "one", dict(me=world["me"], cast=world["cast"]))
    for user, reply in world["log"]:
        made.add("turn", user=user, reply=reply, delta={"minutes": 5})
    return made


def main(split="dev", quiet=False):
    from zenith_engine.rp.check import inspect
    worlds = json.loads((HERE / "worlds.json").read_text(encoding="utf-8"))
    cases = [c for c in json.loads((HERE / "cases.json").read_text(encoding="utf-8")) if c["split"] == split]
    kinds, wrong, clean = {}, 0, sum(not c["want"] for c in cases)
    with tempfile.TemporaryDirectory() as box:
        rooms = {k: stage(box, k, w) for k, w in worlds.items() if any(c["world"] == k for c in cases)}
        for c in cases:
            found = [f for f in inspect(rooms[c["world"]], c["user"], c["reply"]) if f["severity"] == "error"]
            got, want = {f["rule"] for f in found}, {KINDS[w] for w in c["want"]}
            for w in want:
                kinds.setdefault(w, []).append(w in got)
            wrong += not want and bool(got)
            if got != want and not quiet:
                print(f"  {c['id']}　鳴るべき {sorted(want)}　鳴った {[(f['rule'], f['detail'][:40]) for f in found]}")
    hit, n = sum(map(sum, kinds.values())), sum(map(len, kinds.values()))
    print(f"{split}：重大な違反の検出 {hit}/{n}（{hit / n:.0%}）　" + "・".join(f"{k.removeprefix('rp_')} {sum(v)}/{len(v)}" for k, v in kinds.items()) + f"　正しい返事での誤報 {wrong}/{clean}")
    return hit, n, wrong, clean


if __name__ == "__main__":
    main("hold" if "--hold" in sys.argv else "dev")
