"""自走。次の役の作業票を発行し、モデルを呼び、結果を検査して保存する。確定と採用は、しない。

呼び出し回数の上限は必須。--ahead を付けると、確定を待つ場面を仮に済んだとみなして、先の場面も書く。
"""
from datetime import datetime, timezone
import json

from ..base import ZenithError, require
from ..direct import desk, flow, tickets
from ..store import Work
from .models import VIA

# 役ごとの力加減。--effort と --roles が優先する。
DEFAULTS = {"talker": {"effort": "medium"}, "writer": {"effort": "high"}, "reviser": {"effort": "medium"}, "verifier": {"effort": "medium"}, "reader": {"effort": "low"}, "architect": {"effort": "high"}}


def run(root, calls, via="claude", ahead=0, roles=None, plan=False, log=print, **options):
    require(calls >= 1, "--max-calls は1以上")
    roles, used, cost, tries, trail = roles or {}, 0, 0.0, {}, []
    while used < calls:
        work = Work(root)
        move = next((m for m in flow.moves(work, ahead) if m["role"] != "author"), None)
        if move is None or (move["role"] == "architect" and not plan):
            break
        name = (move.get("scene"), move["role"])
        tries[name] = tries.get(name, 0) + 1
        if tries[name] > flow.ROUNDS:
            trail.append(dict(scene=move.get("scene"), role=move["role"], result=f"{flow.ROUNDS}回で直らないため、止めた"))
            break
        setting = {**DEFAULTS.get(move["role"], {}), **options, **roles.get(move["role"], {})}
        log(f"[{used + 1}/{calls}] {tickets.ROLES[move['role']]}　{move.get('scene', '')}　{move['why']}")
        used += 1
        answer = {"out": None}
        try:
            answer = VIA[via](flow.ticket(work, move), **setting)
            cost += answer["cost"] or 0
            result = desk.store(work, move, answer["text"])
        except ZenithError as error:
            result = dict(error=str(error))
            log(f"    {error}")
        trail.append(dict(scene=move.get("scene"), role=move["role"], result=result))
        (work.root / "reports").mkdir(exist_ok=True)
        with (work.root / "reports" / "run.jsonl").open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(dict(at=datetime.now(timezone.utc).isoformat(timespec="seconds"), via=via, model=setting.get("model"), out=answer["out"], **trail[-1]), ensure_ascii=False) + "\n")
    return dict(calls=used, cost_usd=round(cost, 4), trail=trail, next=flow.step(Work(root)))
