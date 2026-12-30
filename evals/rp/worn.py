"""使い古した言い方の警告が、人の文章で鳴る割合と、仕込んだくり返しを見つける割合。

    python3 evals/rp/worn.py

人の文章は、公有の小説（evals/craft/serials.py が取ってくる調整用の5作）を、返事の長さに切って並べた物。
"""
from pathlib import Path
import random
import sys
import tempfile
import json

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "skills/zenith-engine/scripts"), str(HERE), str(HERE.parent / "craft")]
SIZE, RUN = 350, 12
SAID = ["絶対に離さないから", "今夜は帰さない", "お前は俺のものだ", "馬鹿なことを言うな", "心配しなくていい", "君は本当にずるい人だ", "その目で見るな", "私が全部覚えています"]
TOLD = ["　耳の先を赤くして、視線を窓へ逃がした。", "　喉の奥で、低く笑った。", "　指先で、髪の端をもてあそんだ。", "　まるで捨てられた子犬のように、肩を落とした。", "　唇の端を、わずかに吊り上げた。", "　長い睫毛を伏せて、息を細く吐いた。"]


def replies():
    """人の小説を、段落の切れ目で返事の長さに切る。→ [[返事, …RUN個], …]"""
    import serials
    out = []
    for w in serials.works("dev"):
        now, rows = "", []
        for line in "\n".join(serials.episodes(w)).split("\n"):
            now += line + "\n"
            if len(now) >= SIZE:
                rows, now = [*rows, now], ""
        out += [rows[i:i + RUN] for i in range(0, len(rows) - RUN + 1, RUN)]
    return out


def main(limit=150):
    from run import stage
    from zenith_engine.rp import worn
    world = json.loads((HERE / "worlds.json").read_text(encoding="utf-8"))["light"]
    rng = random.Random(5)
    chunks = rng.sample(found := replies(), min(limit, len(found)))
    rung, hits, n = 0, {"台詞": [], "地の文": []}, 0
    with tempfile.TemporaryDirectory() as box:
        made = stage(box, "w", {**world, "log": []})

        def put(rows):
            made.rows[:] = [dict(n=i, op="turn", user="", reply=r, delta={}) for i, r in enumerate(rows, 1)]
        for rows in chunks:
            put(rows[:-1])
            rung += bool(worn.check(made, rows[-1]))
            n += 1
            for kind, bank in (("台詞", SAID), ("地の文", TOLD)):
                line = rng.choice(bank)
                line = f"「{line}」\n" if kind == "台詞" else line + "\n"
                at = set(rng.sample(range(len(rows) - 1 - 8, len(rows) - 1), 3))
                put([r + line * (i in at) for i, r in enumerate(rows[:-1])])
                hits[kind].append(any(f["quote"].strip("「」　。")[:4] in line for f in worn.check(made, rows[-1] + line)))
    print(f"人の文章 {n}本のうち、鳴った {rung}（{rung / n:.0%}）　仕込んだくり返しの検出 " + "・".join(f"{k} {sum(v)}/{len(v)}" for k, v in hits.items()))
    return rung, n, hits


if __name__ == "__main__":
    main()
