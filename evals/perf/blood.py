"""同じ言い回し探しの芯を、Python と Blood で比べる。Blood の側は、起動と受け渡しの時間も含む。

    python3 evals/perf/blood.py path/to/blood

Blood（https://github.com/anomalyco/blood）は、LLVM で機械語にする新しい言語。測った版は 0.0.26。
"""
from collections import defaultdict
from pathlib import Path
import random
import statistics
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
LONG = 10


def python(scenes):
    """場面ごとの文の並び → [(位置, 長さ, 出てくる場面)]。check/habit.py の repeated と同じ探し方。"""
    grams = [{b[i:i + LONG] for b in s for i in range(len(b) - LONG + 1)} for s in scenes]
    once, twice, where = set(), set(), defaultdict(set)
    for g in grams:
        twice |= once & g
        once |= g
    for n, g in enumerate(grams):
        for x in twice & g:
            where[x].add(n)
    out, at = [], 0
    for scene in scenes:
        for body in scene:
            i = 0
            while i <= len(body) - LONG:
                size, home = LONG, where.get(body[i:i + LONG])
                if home is None:
                    i += 1
                    continue
                while i + size < len(body) and (then := where.get(body[i + size - LONG + 1:i + size + 1])) and len(both := home & then) > 1:
                    home = both
                    size += 1
                out.append((at + i, size, tuple(sorted(home))))
                i += size
            at += len(body) + 1
        at += 1
    return out


def native(program, scenes):
    raw = "".join("".join(b + "\x01" for b in s) + "\x02" for s in scenes).encode("utf-32-le")
    done = subprocess.run([str(program)], input=raw, capture_output=True, check=True)
    return [(int(a), int(b), tuple(map(int, home))) for a, b, *home in (row.split() for row in done.stdout.splitlines())]


def novel(rng, count):
    """作り物の連載。3割の話に、前の話の1文が混ざる。"""
    solid = [chr(0x4E00 + rng.randrange(6000)) for _ in range(1200)]
    kana = "あいうえおかきくけこさしすせそたちつてとなにぬねのはまみもやらりるれわをん"
    words = ["".join(rng.choices(solid, k=rng.randint(1, 2))) + "".join(rng.choices(kana, k=rng.randint(0, 3))) for _ in range(9000)]
    out = [["".join(rng.choice(words) + rng.choice("をにがはでと") for _ in range(rng.randint(3, 8))) for _ in range(80)] for _ in range(count)]
    for n in range(1, count):
        if rng.random() < .3:
            out[n].append(rng.choice(out[rng.randrange(n)]))
    return out


def middle(run, times=3):
    spent = []
    for _ in range(times):
        start = time.perf_counter()
        got = run()
        spent.append(time.perf_counter() - start)
    return statistics.median(spent), got


def main(blood):
    with tempfile.TemporaryDirectory() as box:
        program = Path(box) / "phrases"
        subprocess.run([str(Path(blood).resolve()), "build", ".", "-o", str(program)], cwd=HERE / "phrases", check=True, capture_output=True)
        for count in (10, 100, 500):
            data = novel(random.Random(5), count)
            (slow, a), (fast, b) = middle(lambda: python(data)), middle(lambda: native(program, data))
            print(f"{count}話　{sum(len(b) for s in data for b in s):,}字　Python {slow:.3f}秒　Blood {fast:.3f}秒　{slow / fast:.1f}倍　結果は{'同じ' if a == b else '違う'}（{len(a)}件）")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
