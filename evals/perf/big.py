"""大きな作品で、コマンド1回にかかる時間。毎回、新しいプロセスで起動する所から測る。

    python3 evals/perf/big.py                  500話。各コマンドを5回ずつ、中央値
    python3 evals/perf/big.py --scenes 100     話数を変える
    python3 evals/perf/big.py --keep フォルダ    作った作品を残す（プロファイルを取る時）

本文は作り物。同じ種から、いつも同じ作品ができる。出力の指紋も出すので、速くした前と後で、答えが変わっていないかを比べられる。
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ENTRY = HERE.parents[1] / "skills/zenith-engine/scripts/zenith.py"
sys.path.insert(0, str(ENTRY.parent))
from zenith_engine.base import digest, save, write_text  # noqa: E402
from zenith_engine.store import Work, create  # noqa: E402

NAMES = ("朝倉", "番場", "千秋", "堂本", "江口", "藤代", "五味", "葉山", "一ノ瀬", "城之内", "黒木", "真壁")
PLACES = ("港", "灯台", "倉庫", "市場", "駅", "坂道", "書庫", "屋上", "教会", "船着き場")
THINGS = ("鍵", "手紙", "時計", "地図", "鞄", "帳簿", "切符", "写真", "傘", "短刀")
DEEDS = ("差し出した", "机に置いた", "握りしめた", "棚へ戻した", "受け取った", "光にかざした", "袖で拭いた", "引き出しに隠した")
PARTS = ("目を伏せた", "肩をすくめた", "眉をひそめた", "唇を噛んだ", "息を吐いた", "首を傾げた", "指を組んだ", "顎を引いた")
LIKE = ("紙", "猫", "石", "硝子", "古い機械", "濡れた犬", "凧", "影絵")
SAYS = ("それは、昨日の話だ", "まだ間に合うと思うか", "先に行ってくれ", "その名前は出すな", "約束は覚えている", "誰にも言っていない")
SKY = ("雨が、また強くなった", "風が窓を鳴らした", "鐘が三つ鳴った", "霧が港を隠した", "灯りが一つ消えた")
COMMANDS = (["status"], ["next"], ["check", "last"], ["habit"], ["gap"], ["threads"], ["alibi"], ["state", "--at", "50.10"], ["recall", "鍵 港"])


def sentence(rng, cast):
    who, other = rng.sample(cast, 2)
    thing, place = rng.choice(THINGS), rng.choice(PLACES)
    word = "".join(chr(0x4E00 + rng.randrange(3000)) for _ in range(2))      # 話ごとに違う語。どの文も同じ、にはならないように
    return rng.choice((
        f"{who}は{place}で、{word}の{thing}を{rng.choice(DEEDS)}。",
        f"{who}は{other}から{rng.choice(PARTS)}。",
        f"まるで{rng.choice(LIKE)}のように、{word}は{place}の隅で黙っていた。",
        f"{rng.choice(SKY)}。",
        f"{other}が{word}を探している間に、{who}は{place}へ向かった。",
        f"「{rng.choice(SAYS)}」と{who}は言った。",
        f"{word}の匂いがして、{who}は{rng.choice(PARTS)}。",
        f"{place}の{word}には、{thing}が{rng.randint(2, 9)}つ並んでいた。",
    ))


def body(rng, cast, size):
    out, have = [], 0
    while have < size:
        line = "　" + "".join(sentence(rng, cast) for _ in range(rng.randint(1, 4)))
        out.append(line)
        have += len(line)
    return "\n".join(out) + "\n"


def build(root, count, rng):
    """count 話の作品。最後の1話だけ、稿があって確定していない。"""
    people = {f"p{n}": name for n, name in enumerate(NAMES)}
    create(root, "長い連載", length=[1500, 2600])
    save(root / "canon/people.json", {
        "people": {k: {"name": v, "voice": "短く話す。", "start": {"place": PLACES[n % len(PLACES)]}} for n, (k, v) in enumerate(people.items())},
        "stock": {"coin": {"name": "銀貨", "count": 5000}}})
    facts = []
    for n in range(count):
        who = f"p{n % len(NAMES)}"
        row = {"id": f"f{n}", "text": f"{people[who]}は{PLACES[n % 10]}の{THINGS[n * 7 % 10]}{n}番を持っている。"}
        if n % 5 == 0:
            row |= {"known": [who], "secret": {"words": [f"{THINGS[n * 7 % 10]}{n}番の持ち主"], "reveal": [n // 10 + 1, 9]}}
        facts.append(row)
    save(root / "canon/facts.json", {
        "facts": facts,
        "threads": [{"id": f"t{n}", "kind": "clue", "text": f"{THINGS[n % 10]}の傷{n}", "word": f"傷{n}", "due": n // 2 + 3} for n in range(count // 5)],
        "rules": [{"id": "radio", "say": "嵐の間は無線を使わない。", "ban": ["無線で呼ん"], "since": 2, "until": 9}]})
    drafts = {}
    for n in range(count):
        key, cast = f"s{n:04}", rng.sample(list(people), 4)
        beats = [{"id": f"b{i}", "who": cast[i % 2], "do": "話を進める", "mark": THINGS[(n + i) % 10]} for i in range(3)]
        card = {"id": key, "at": [n // 10 + 1, n % 10 + 1], "pov": cast[0], "cast": cast, "goal": "次へ進む", "stop": "扉が閉まる",
                "place": PLACES[n % 10], "beats": beats}
        beats[0] |= {"but": "思った相手ではない", "spend": {"coin": 1}}
        save(root / f"plan/{key}.json", card)
        drafts[key] = card, body(rng, [people[c] for c in cast], 1900)
    work = Work(root)
    for n, (key, (card, text)) in enumerate(drafts.items()):
        if n == count - 1:
            write_text(root / f"drafts/{key}.r1.txt", text)
            continue
        write_text(root / f"accepted/{key}.txt", text)
        shift = [{"set": f"{card['pov']}.place", "to": card["place"]}, {"know": f"f{n}", "who": card["cast"][:2] + ["reader"]}, {"stock": "coin", "by": -1}]
        shift += [{"thread": f"t{n // 5}", "act": "plant" if n % 5 == 0 else "touch"}] if n // 5 < count // 5 else []
        work.journal.add("accept", key, at=card["at"], branch="main", changes=shift, by="ai",
                         draft=dict(file=f"accepted/{key}.txt", sha256=digest(text), chars=len(text)), check=dict(errors=0, claims="ok"))
    return key


def once(root, args):
    """入れたままのスキルと同じく、コンパイル済みの控えが無い所から動かす。"""
    env = {**os.environ, "PYTHONPYCACHEPREFIX": str(root / "none"), "PYTHONHASHSEED": "0"}
    start = time.perf_counter()
    done = subprocess.run([sys.executable, str(ENTRY), "--work", str(root), *args], capture_output=True, env=env)
    return time.perf_counter() - start, done


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--scenes", type=int, default=500)
    p.add_argument("--times", type=int, default=5)
    p.add_argument("--keep")
    p.add_argument("--json", action="store_true")
    a = p.parse_args()
    with tempfile.TemporaryDirectory() as box:
        root = Path(a.keep or box) / "long"
        last = f"s{a.scenes - 1:04}" if (root / "zenith.json").is_file() else build(root, a.scenes, random.Random(5))
        out = {}
        for command in (["--help"], *COMMANDS):
            args = [last if x == "last" else x for x in command]
            runs = [once(root, args) for _ in range(a.times)]
            done = runs[-1][1]
            if b"Traceback" in done.stderr or done.returncode not in (0, 1):
                raise SystemExit(f"{args}：{done.stderr.decode('utf-8', 'replace')[-1500:]}")
            said = done.stdout.replace(str(root).encode(), b"").replace(b"\r\n", b"\n")
            out[" ".join(command)] = dict(seconds=round(statistics.median(t for t, _ in runs), 3), mark=sha256(said).hexdigest()[:12], bytes=len(said))
        if a.json:
            print(json.dumps(out, ensure_ascii=False, indent=1))
        else:
            for name, row in out.items():
                print(f"{name:<18}{row['seconds']:>8.3f}秒   {row['mark']}   {row['bytes']:,} バイト")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
