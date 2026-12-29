"""崩した台詞の検定。戯曲の本物の台詞に傷を1つ付け、声の検査が気づくかと、本物に文句を言わないかを測る。

    python evals/voice/breaks.py                  調整用の作品で測る
    python evals/voice/breaks.py --split holdout  確認用の作品で測る（調整には使わない）

傷は6種類。1行ごとの物は、一人称、終わり方、敬体と常体、呼び方、原作の丸写し。
もう1つは、10行のまとまりを、同じ作品の別の人物の10行と取り替える物。
傷を付ける時は、その人物が作品の全部で一度も使っていない言い方だけを選ぶ。検査は、伏せていない分しか知らない。
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
import random
import re
import sys
import time

from run import plays, trials
from zenith_engine.lang.speakers import selves
from zenith_engine.voice.book import HONOR, Book
from zenith_engine.voice.match import Match, clean
from zenith_engine.voice.profile import ending, polite, sentences, traits

FIRST = ["俺", "私", "僕", "あたし", "わし"]
RAW = re.compile(r"わたくし|あたし|わたし|私|僕|ぼく|俺|おれ|わし|儂")
ENDS = {"ぜ": "ぜ", "ぞ": "ぞ", "わ・わよ": "わよ", "かしら": "かしら", "じゃ・のう": "のじゃ", "っす": "っす", "ござる": "でござる"}
CALLS = ["さん", "君", "様", "ちゃん", "殿", "先生"]
TO_PLAIN = [(r"でした", "だった"), (r"です", "だ"), (r"ました", "た"), (r"でしょう", "だろう"), (r"ません", "ない")]
LINE = ("一人称", "終わり方", "敬体と常体", "呼び方", "丸写し")
RULE = {"一人称": "voice_self", "終わり方": "voice_ending", "敬体と常体": "voice_polite", "呼び方": "voice_call"}


def hurt(kind, text, whole, calls, pick):
    """傷を付けた台詞。付けられなければ None。"""
    said = sentences(text)
    if kind == "一人称":
        new, spot = [w for w in FIRST if not whole["first"][w]], RAW.search(text)
        return text.replace(spot[0], pick(new)) if new and spot and selves(text) else None
    if kind == "終わり方":
        new = [k for k in ENDS if not whole["ends"][k]]
        fits = said and re.search(r"[うくすつぬむるぐぶいただ](?:よ|ね|な|さ)?$", said[-1]) and ending(said[-1]) in ("だ", "のだ", "のよ・なの", "さ", None)
        return re.sub(r"(?:よ|ね|な|さ)?[。！？…]*$", ENDS[pick(new)] + "。", text) if new and fits else None
    if kind == "敬体と常体":
        if whole["style"] < 20 or not said:
            return None
        if whole["polite"] <= .01 and re.search(r"(?:だ|のだ)(?:よ|ね|な)?$", said[-1]):
            return re.sub(r"だ(よ|ね|な)?[。！？…]*$", r"です\1。", text)
        tones = [polite(s) for s in said]
        if whole["polite"] >= .95 and True in tones and False not in tones:
            made = text
            for a, b in TO_PLAIN:
                made = made.replace(a, b)
            return made if True not in [polite(s) for s in sentences(made)] and False in [polite(s) for s in sentences(made)] else None
    if kind == "呼び方":
        for target, form in calls["book"].addressed(text):
            used = calls["all"].get(target)
            if used:
                base = re.sub(f"(?:{HONOR})$", "", form)
                new = [base + h for h in CALLS if base + h not in used]
                return text.replace(form, pick(new), 1) if new else None
    return None


def job(args):
    work, rows = args
    pick, seen, hit, misses, false = random.Random(work).choice, Counter(), Counter(), [], []
    everyone = Book(rows)
    for _, known, tests in trials({work: rows}):
        book = Book([r for v in known.values() for r in v])
        match, cast = Match(book), list(known)
        whole = {w: traits(everyone.by[w]) for w in cast}
        groups = defaultdict(list)
        for w, chunk in tests:
            groups[w].append([r["text"] for r in chunk])
        for w, chunks in groups.items():
            calls = dict(book=everyone, all=everyone.calls(w))
            for chunk in chunks:
                seen["本物のまとまり"] += 1
                hit["本物のまとまり"] += bool(match.whole(w, chunk, cast))
                others = [x for x in groups if x != w]
                if others:
                    seen["別人の10行"] += 1
                    hit["別人の10行"] += bool(match.whole(w, pick(groups[pick(others)]), cast))
                for text in chunk:
                    seen["本物の行"] += 1
                    found = [f for f in match.line(w, text, cast=cast)]
                    if match.copied(w, text):
                        found.append(("voice_copy", text, ""))
                    hit["本物の行"] += bool(found)
                    for f in found:
                        hit["誤報 " + f[0]] += 1
                        false.append((f[0], w, f[1], f[2], text[:50]))
                    for kind in LINE[:4]:
                        bad = hurt(kind, text, whole[w], calls, pick)
                        if bad and bad != text:
                            seen[kind] += 1
                            ok = any(f[0] == RULE[kind] for f in match.line(w, bad, cast=cast))
                            hit[kind] += ok
                            if not ok:
                                misses.append((kind, w, whole[w]["lines"], bad[-40:]))
        for w, mine in known.items():
            for r in mine[::max(1, len(mine) // 6)]:
                if len(clean(r["text"])) >= 20:
                    seen["丸写し"] += 1
                    hit["丸写し"] += bool(match.copied(w, r["text"][:-6] + "のです。"))
    return dict(work=work, seen=dict(seen), hit=dict(hit), misses=misses, false=false)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["dev", "holdout"], default="dev")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--show", type=int, default=0, help="見逃しと誤報の実例を、種類ごとにこの数だけ出す")
    a = parser.parse_args()
    start = time.perf_counter()
    with ProcessPoolExecutor() as pool:
        parts = list(pool.map(job, plays.corpus(a.split).items()))
    seen, hit = Counter(), Counter()
    for p in parts:
        seen.update(p["seen"])
        hit.update(p["hit"])
    rate = {k: round(hit[k] / seen[k], 3) for k in (*LINE, "別人の10行", "本物の行", "本物のまとまり") if seen[k]}
    out = dict(rate=rate, seen=dict(seen), line=round(sum(rate[k] for k in LINE if k in rate) / sum(k in rate for k in LINE), 3), seconds=round(time.perf_counter() - start, 1))
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return
    print(f"傷のある台詞に気づいた割合（{out['seconds']}秒）")
    for k in (*LINE, "別人の10行"):
        print(f"  {k}：{rate.get(k, 0):.1%}（{hit[k]}/{seen[k]}）")
    print(f"  行ごとの5種類の平均：{out['line']:.1%}\n本物への誤報\n  行：{rate['本物の行']:.2%}（{hit['本物の行']}/{seen['本物の行']}）　まとまり：{rate['本物のまとまり']:.1%}（{hit['本物のまとまり']}/{seen['本物のまとまり']}）")
    for k in sorted(k for k in hit if k.startswith("誤報")):
        print(f"    {k[3:]}：{hit[k]}")
    if a.show:
        for name in ("misses", "false"):
            by = defaultdict(list)
            for p in parts:
                for m in p[name]:
                    by[m[0]].append(m[1:])
            for k, v in by.items():
                random.Random(1).shuffle(v)
                print(name, k, *v[:a.show], sep="\n    ")


if __name__ == "__main__":
    sys.exit(main())
