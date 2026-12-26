"""採点役（開発用。1組につき、実モデルを2回呼ぶ）。勝ち負けは本人の選択で決め、ここの結果は参考にする。

    python3 evals/duel/judge.py round 出力.json [課題 …]    4課題の稿に順位を付ける
    python3 evals/duel/judge.py flaws 出力.json             傷を1つ付けた稿を、下に置けるか
"""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "skills/zenith-engine/scripts"))
from zenith_engine.connect.models import claude  # noqa: E402
from zenith_engine.judge import duel  # noqa: E402
from zenith_engine.store import Work  # noqa: E402

MODEL, EFFORT = "opus", "medium"
ARMS = ("engine", "notalk", "plain", "old")


def rank(key, ask, drafts, raw):
    """返事は raw に残す。途中で止まっても、同じ票を2度呼ばない。"""
    texts, votes = dict(zip(duel.SIDES, drafts)), []
    for n, sheet in enumerate(duel.sheets(ask, *drafts), 1):
        target = raw / f"{key}.{n}.txt"
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            got = claude(sheet["prompt"], MODEL, EFFORT)
            target.write_text(got["text"], encoding="utf-8")
            with (HERE / "calls.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(dict(call=f"{raw.name}/{key}.{n}", model=MODEL, effort=EFFORT, out=got["out"], usd=round(got["cost"], 3)), ensure_ascii=False) + "\n")
        votes.append(duel.read(target.read_text(encoding="utf-8"), sheet["order"], texts))
    return dict(duel.settle(votes), votes=votes)


def named(result, names):
    """a・b・c・d を、書き手の名に直す。"""
    side = dict(zip(duel.SIDES, names))
    votes = [dict(v, first=side[v["first"]], drafts={side[s]: r for s, r in v["drafts"].items()}, rank={side[s]: n for s, n in v["rank"].items()}) for v in result["votes"]]
    return dict(rank={side[s]: n for s, n in result["rank"].items()}, winner=side.get(result["winner"], "split"), votes=votes)


def main(mode, target, *only):
    tasks = json.loads((HERE / "tasks.json").read_text(encoding="utf-8"))["tasks"]
    jobs = []
    if mode == "round":
        for name in only or tasks:
            work, arms = Work(HERE / "works" / name), [a for a in ARMS if (HERE / "drafts" / f"{name}.{a}.txt").exists()]
            jobs.append((name, duel.brief(work, work.card(tasks[name]["scene"])), arms, [(HERE / "drafts" / f"{name}.{a}.txt").read_text(encoding="utf-8") for a in arms]))
    else:
        for row in json.loads((HERE / "flaws/pairs.json").read_text(encoding="utf-8")):
            work = Work(ROOT / row["work"])
            jobs.append((row["id"], duel.brief(work, work.card(row["scene"])), ["good", "worse"], [(ROOT / row["good"]).read_text(encoding="utf-8"), (HERE / "flaws" / f"{row['id']}.worse.txt").read_text(encoding="utf-8")]))
    raw = HERE / "raw" / Path(target).stem
    with ThreadPoolExecutor(4) as pool:
        done = {key: pool.submit(lambda k, a, n, d: named(rank(k, a, d, raw), n), key, ask, arms, drafts) for key, ask, arms, drafts in jobs}
    out = {k: r.result() for k, r in done.items()}
    seen = [v for r in out.values() for v in r["votes"]]
    tops = [v for v in seen if sum(n == 1 for n in v["rank"].values()) == 1]
    doc = dict(judge=f"{MODEL}・{EFFORT}", calls=len(seen), first_seen_wins=round(sum(v["rank"][v["first"]] == 1 for v in tops) / len(tops), 2) if tops else None, sets=out)
    (HERE / target).write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(out)}組を採点した。結果は {target}")


if __name__ == "__main__":
    main(*sys.argv[1:])
