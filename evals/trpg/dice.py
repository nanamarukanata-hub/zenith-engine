"""dice.rb に渡す行を作る。[BCDice の ID, 送る文, 期待]（期待は「成否」「出目」「読めない」）"""
import importlib.util
import json
from pathlib import Path
import tempfile

SPEC = importlib.util.spec_from_file_location("trpg_bench", Path(__file__).resolve().parent / "run.py")
bench = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bench)

from zenith_engine.trpg.check import inspect  # noqa: E402
from zenith_engine.trpg.dice import LABEL, SYSTEMS, command, head, under  # noqa: E402
from zenith_engine.trpg.out import ask, piece  # noqa: E402
from zenith_engine.trpg.table import Table  # noqa: E402


def lines():
    # 持っている書式の全部。値は、小さい数、0、負の数、大きい数。
    for key, row in SYSTEMS.items():
        low = under(key, None)
        for value in (1, 5, 50, 99) if row.get("top") == 99 else (1, 5, 10) if low else (3, 0, -1, 12):
            # 1の半分は0で、BCDice は成否を出さない。技能1で難しい判定をすることは無いので、除く。
            for level in (None, *(row.get("levels", {}) if value > 1 else ())):
                for dice in (1, 3):
                    text = command(key, None, "技", None if low else 7, level, dice).replace("{技}", str(value))
                    yield key, text, "成否"
            if not low:
                yield key, command(key, None, "技").replace("{技}", str(value)), "出目"
    # 問題の設定の、駒と手がかり。ココフォリアと同じように、名前を値へ置き換える。
    doc = json.loads((bench.HERE / "cases.json").read_text(encoding="utf-8"))
    for case in doc["cases"]:
        with tempfile.TemporaryDirectory() as box:
            t = Table(bench.base.build(bench.base.edited(doc["worlds"][case["world"]], case["edits"]), Path(box), False))
            rules = {f["rule"] for f in inspect(t)["findings"]}
            values = {}
            for key in t.pieces:
                data = piece(t, key)["data"]
                values = {**{s["label"]: s["value"] for s in data["status"]}, **{p["label"]: p["value"] for p in data["params"]}, **t.vars}
                for line in data["commands"].split("\n"):
                    if head(line) and not {"label_missing", "value_range"} & rules:
                        yield t.system, LABEL.sub(lambda m: str(values[m[1]]), line), "出目" if head(line)["fine"] else "読めない"
            for c in t.clues.values():
                if "roll" in c and not {"roll_target", "roll_level"} & rules:
                    yield t.system, LABEL.sub("5", ask(t, c)), "成否"


if __name__ == "__main__":
    print(json.dumps(sorted(set(lines())), ensure_ascii=False))
