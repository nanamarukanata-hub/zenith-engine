"""長いなりきりで、昔のことを聞かれた時に、答えが票に載っている割合。モデルは呼ばない。

    python3 evals/rp/memory.py          調整用
    python3 evals/rp/memory.py --hold   確認用（最後に1回だけ）

300回のやり取りの中に、1度だけ出た出来事を散らしておき、最後に聞く。聞かれない出来事も48混ぜてある。
"""
import json
from pathlib import Path
import random
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "skills/zenith-engine/scripts"), str(HERE)]
TURNS, DAYS, START, SEEDS = 300, 10, 480, 10       # 回数／作中の日数／始まりの時刻／出来事の置き場所を変えて測る回数
SPOTS = ["桟橋", "灯台の階段", "台所", "網小屋", "坂の途中", "裏の畑", "船の上", "物置", "浜", "郵便局の前"]
USER = ["　俺は{a}を{b}。\n「{c}」", "「{c}」\n　俺は{a}を{b}。", "　{a}を{b}ながら、凪のほうを見た。\n「{c}」"]
THING = ["ランプの芯", "工具箱", "濡れた軍手", "縄", "帳面", "やかん", "古い海図", "麦わら帽子", "釘の箱", "水筒", "懐中電灯", "錆びた歯車", "木箱", "毛布", "レンズの布", "油の缶"]
ACT = ["持ち上げた", "床に置いた", "棚へ戻した", "手で拭いた", "隣へ渡した", "日なたに出した", "抱え直した", "黙って眺めた"]
TALK = ["これ、どこに置けばいい", "もう少しで終わると思う", "今日は風が強いな", "少し休まないか", "鉄さんは機嫌が悪いのか", "この部品、まだ使えるな", "腹が減った", "手が足りない",
        "明るいうちに片づけよう", "音がしなかったか", "潮の匂いがする", "昨日より暑い"]
BODY = ["　凪は{a}を{b}。窓の外で、海鳥が二度鳴いた。", "　鉄造が{a}を{b}。何か言いかけて、やめた。", "　波の音が近くなった。凪は袖をまくり、{a}を{b}。", "　階段の下で、鉄造の咳が聞こえた。凪は少し待ってから、{a}を{b}。"]
ANSWER = ["「そこでいいですよ。あとで、まとめて運びますから」", "「急がなくていいです。日は、まだありますし」", "「渡さん、右のほうを持ってください。左は、板が弱いので」", "「坊主、口より手を動かせ。日が暮れるぞ」", "「……そうですね。私も、そう思います」",
          "「わしは知らん。凪に聞け」", "「それ、昔はもっと重かったんです。中身が詰まっていて」", "「お茶、いれますね。熱いのでいいですか」"]


def filler(rng):
    pick = lambda: dict(a=rng.choice(THING), b=rng.choice(ACT))  # noqa: E731
    user = rng.choice(USER).format(a=rng.choice(THING), b=rng.choice(ACT[:-1]).replace("た", "") + "た", c=rng.choice(TALK))
    rows = [rng.choice(BODY).format(**pick()) + "\n" + rng.choice(ANSWER) for _ in range(rng.randint(2, 4))]
    return user, "\n".join(rows)


def script(cases, seed):
    """→ [(相手の番, 返事, 変化)]。出来事は、最後の30回より前に置く。"""
    rng, rows = random.Random(seed), []
    room = (TURNS - 30) // len(cases)
    at = {i * room + rng.randrange(room): c for i, c in enumerate(cases)}
    place = SPOTS[0]
    for n in range(TURNS):
        user, reply = filler(rng)
        delta = {"minutes": DAYS * 1440 // TURNS, "line": f"{place}で{rng.choice(['凪', '鉄造', '渡'])}が{rng.choice(THING)}を{rng.choice(ACT)}"}
        if n % 12 == 0:
            place = rng.choice(SPOTS)
            delta["set"] = [{"who": "scene", "key": "place", "to": place}]
        if n in at:
            c = at[n]
            # 出来事は、返事の前半とは限らない。
            parts = reply.split("\n")
            cut = rng.randrange(0, len(parts) + 1, 2) if len(parts) > 1 else 0
            reply = "\n".join([*parts[:cut], c["reply"], *parts[cut:]])
            user = c.get("user", user)
            delta = {**delta, "line": c["line"], **({"told": c["told"]} if "told" in c else {})}
            c["day"] = (START + (n + 1) * (DAYS * 1440 // TURNS)) // 1440 + 1
        rows.append((user, reply, delta))
    return rows


def main(split="dev", quiet=False, line=True):
    from run import stage
    from zenith_engine.rp.session import tidy
    from zenith_engine.rp.turn import build
    world = json.loads((HERE / "worlds.json").read_text(encoding="utf-8"))["light"]
    rows = json.loads((HERE / "memory.json").read_text(encoding="utf-8"))
    cases, noise = [c for c in rows if c["split"] == split], [c for c in rows if c["split"] == "noise"]
    kinds, sizes, lost = {}, [], {}
    for seed in range(SEEDS):
        with tempfile.TemporaryDirectory() as box:
            made = stage(box, "light", {**world, "log": []})
            made.doc["clock"], order = START, random.Random(seed).sample(cases + noise, len(cases) + len(noise))
            for user, reply, delta in script(order, seed):
                delta = tidy(made, {k: v for k, v in delta.items() if line or k not in ("line", "told")})[0]
                made.rows.append(dict(n=len(made.rows) + 1, op="turn", user=user, reply=reply, delta=delta))
            today = made.now().minutes // 1440 + 1
            for c in cases:
                ask = c["ask"].replace("{日}", f"{c['day']}日目").replace("{前}", f"{today - c['day']}日前")
                ticket = build(made, ask)
                body = ticket.split("\n## 直前のやり取り")[0]
                hit = any(a in body for a in c["answer"].split("|"))
                kinds.setdefault(c["kind"], []).append(hit)
                sizes.append(len(ticket))
                lost[c["ask"], c["answer"]] = lost.get((c["ask"], c["answer"]), 0) + (not hit)
    if not quiet:
        for (ask, answer), n in sorted(lost.items(), key=lambda x: -x[1]):
            if n:
                print(f"  {n}/{SEEDS}回、載っていない　{ask}　→ {answer}")
    hit, n = sum(map(sum, kinds.values())), sum(map(len, kinds.values()))
    print(f"{split}{'' if line else '・返事に1行が付かない時'}：答えが票に載った {hit}/{n}（{hit / n:.0%}）　" + "・".join(f"{k} {sum(v)}/{len(v)}" for k, v in kinds.items()) + f"　票は平均{sum(sizes) // len(sizes):,}字")
    return hit, n


if __name__ == "__main__":
    for line in (True, False):
        main("hold" if "--hold" in sys.argv else "dev", line=line)
