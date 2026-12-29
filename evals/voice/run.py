"""声の検定。戯曲の台詞を伏せ、10行のまとまりを見て、同じ作品の誰の台詞かを当てる。

    python evals/voice/run.py                 調整用の作品で測る
    python evals/voice/run.py --split holdout 確認用の作品で測る（調整には使わない）

1人の台詞を前から3つに分け、1つを伏せて残りで声を測る。これを3回くり返す。
4人から選ぶ正解率は、同じ作品の全員に付けた点から、ほかの3人を選ぶ全部の組み合わせの平均として正確に出す。
"""
import argparse
from collections import Counter, defaultdict
import json
import math
from math import comb
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "skills/zenith-engine/scripts"))
sys.path.insert(0, str(HERE))
import plays  # noqa: E402

LEAST, SIZE, FOLDS = 36, 10, 3


class Old:
    """0.1.0 が数えていた項目だけ（字数、！？…の率、語尾2字の上位5つ、一人称）で当てる。"""
    FIRST = ["私", "僕", "俺", "あたし", "わたし", "わたくし", "自分"]

    def __init__(self, known):
        self.who = {}
        for who, rows in known.items():
            n = len(rows)
            ends = Counter(self.end(r["text"]) for r in rows).most_common(5)
            size = [math.log(len(r["text"])) for r in rows]
            mean = sum(size) / n
            self.who[who] = dict(rate={k: (sum(any(c in r["text"] for c in k) for r in rows) + .5) / (n + 1) for k in ("！!", "？?", "…‥", *self.FIRST)},
                                 ends={e: c / n for e, c in ends}, mean=mean, spread=max(.2, math.sqrt(sum((s - mean) ** 2 for s in size) / n)))

    @staticmethod
    def end(text):
        return text.rstrip("「」『』！？!?…、。 　")[-2:]

    def scores(self, rows):
        out = {}
        for who, p in self.who.items():
            total = 0
            for r in rows:
                for k, rate in p["rate"].items():
                    total += math.log(rate if any(c in r["text"] for c in k) else 1 - rate)
                total += math.log(p["ends"].get(self.end(r["text"]), .02))
                total += -math.log(p["spread"]) - ((math.log(len(r["text"])) - p["mean"]) / p["spread"]) ** 2 / 2
            out[who] = total
        return out


def trials(corpus):
    """(作品, 正解, 伏せた10行, 学ぶための台詞)"""
    for work, rows in corpus.items():
        by = defaultdict(list)
        for r in rows:
            by[r["characterId"]].append(r)
        cast = {w: v for w, v in by.items() if len(v) >= LEAST}
        for fold in range(FOLDS):
            cut = {w: (len(v) * fold // FOLDS, len(v) * (fold + 1) // FOLDS) for w, v in cast.items()}
            known = {w: v[:cut[w][0]] + v[cut[w][1]:] for w, v in cast.items()}
            tests = [(w, v[cut[w][0]:cut[w][1]][i:i + SIZE]) for w, v in cast.items() for i in range(0, cut[w][1] - cut[w][0] - SIZE + 1, SIZE)]
            yield work, known, tests


def measure(corpus, model):
    """作品ごとの正解率を出し、作品の間で平均する。台詞の多い作品だけで決まらないようにする。"""
    table = defaultdict(lambda: [0, 0.0, 0])
    for work, known, tests in trials(corpus):
        m = model(known)
        for who, rows in tests:
            s = m.scores(rows)
            beaten = sum(v < s[who] for k, v in s.items() if k != who)
            row = table[work]
            row[0] += 1
            row[1] += comb(beaten, 3) / comb(len(s) - 1, 3)
            row[2] += beaten == len(s) - 1
    rows = [dict(work=w, bundles=n, four=round(f / n, 3), all=round(a / n, 3)) for w, (n, f, a) in table.items()]
    return dict(four=round(sum(r["four"] for r in rows) / len(rows), 3), all=round(sum(r["all"] for r in rows) / len(rows), 3), bundles=sum(r["bundles"] for r in rows), works=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["dev", "holdout"], default="dev")
    parser.add_argument("--json", action="store_true")
    a = parser.parse_args()
    corpus = plays.corpus(a.split)
    if not corpus:
        sys.exit("戯曲が手元に無い。先に python evals/voice/plays.py を動かす")
    models = {"0.1.0の数え方": Old}
    try:
        from zenith_engine.voice.profile import Guess
        models["声の指紋"] = Guess
    except ImportError:
        pass
    out = {}
    for name, model in models.items():
        start = time.perf_counter()
        out[name] = dict(measure(corpus, model), seconds=round(time.perf_counter() - start, 1))
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return
    for name, r in out.items():
        print(f"{name}：4人から {r['four']:.1%}　全員から {r['all']:.1%}（{r['bundles']}まとまり、{r['seconds']}秒）")
        for w in r["works"]:
            print(f"    {w['four']:.1%}　{w['all']:.1%}　{w['bundles']:4}　{w['work']}")


if __name__ == "__main__":
    main()
