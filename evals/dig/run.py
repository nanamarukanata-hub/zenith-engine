"""取材の道具の確かさと速さ。本文は作り物なので、いつも同じ結果になる。

    python3 evals/dig/run.py

正しい引用（改行、空白、全角と半角の違いを混ぜる）を通すか、壊した引用（数を1つ変える、途中から写す、打ち消しを落とす、2文をつなぐ）を断るかを数える。
"""
from pathlib import Path
import random
import re
import sys
import tempfile
import time
import unicodedata

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "skills/zenith-engine/scripts"), str(ROOT / "evals/perf")]
from big import NAMES, body  # noqa: E402
from zenith_engine.dig import book, ticket  # noqa: E402

FACTS = ("当直は{a}時に始まり、{b}時間ごとに代わる。", "油の樽は1つ{a}キロで、石段を{b}段上げる。", "霧の日は{a}秒ごとに鐘を鳴らし、灯を離れてはいけない。", "昭和{a}年の台風で、窓が{b}枚割れた。", "給金は月{a},{b}00円で、島の手当は出なかった。")


def page(rng):
    lines = body(rng, NAMES, 2500).replace("　", "").split("\n")
    for _ in range(12):
        lines.insert(rng.randrange(len(lines)), rng.choice(FACTS).format(a=rng.randint(10, 59), b=rng.randint(2, 9)))
    return "\n".join(x for x in lines if x) + "\n"


def broken(rng, quote, after):
    """(壊し方, 引用)。"""
    d = re.search(r"\d{2}", quote)
    if d:
        yield "数を変える", quote[:d.start()] + str((int(d[0][0]) % 9) + 1) + quote[d.start() + 1:]
        yield "数の途中から", quote[d.start() + 1:]
    if "ない" in quote or "なかった" in quote:
        yield "打ち消しを落とす", re.sub(r"てはいけない|なかった|ない", "る", quote, count=1)
    yield "2文をつなぐ", quote[:len(quote) // 2] + after[len(after) // 2:]


def main():
    rng, right, wrong, spent = random.Random(11), [0, 0], {}, 0
    with tempfile.TemporaryDirectory() as box:
        dig = book.start(Path(box) / "灯台", "灯台の番の一日")
        for n in range(20):
            dig.put(f"https://h{n}.example/", dict(text=page(rng), title=f"頁{n}", date="", edited="", site="", links=[]))
        for s in dig.sources:
            source = dig.text(s["id"])
            for line, after in zip(source.lines, source.lines[1:]):
                quote = line[:120]
                if not re.search(r"\d", quote):
                    continue
                way = rng.choice((lambda q: q, unicodedata.normalize, lambda q: "\n".join(q[i:i + 15] for i in range(0, len(q), 15)), lambda q: q.translate({0x30 + i: 0xFF10 + i for i in range(10)})))
                start = time.perf_counter()
                right[0] += bool(source.find(way("NFKC", quote) if way is unicodedata.normalize else way(quote)))
                right[1] += 1
                for kind, bad in broken(rng, quote, after[:120]):
                    row = wrong.setdefault(kind, [0, 0])
                    row[0] += not source.find(bad) or bad in "\n".join(source.lines)
                    row[1] += 1
                spent += time.perf_counter() - start
        start = time.perf_counter()
        ticket.sheet(book.Dig(dig.root))
        made = time.perf_counter() - start
    print(f"正しい引用を通した　{right[0]}/{right[1]}")
    for kind, (ok, every) in wrong.items():
        print(f"壊した引用を断った（{kind}）　{ok}/{every}")
    print(f"照合 1件 {spent / (right[1] + sum(v[1] for v in wrong.values())) * 1e6:.0f}マイクロ秒　票を作る（資料20本、{sum(s['chars'] for s in dig.sources):,}字）{made * 1000:.0f}ミリ秒")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
