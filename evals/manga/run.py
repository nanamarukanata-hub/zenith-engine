"""漫画のネームの成績。仕込んだ傷が鳴ったか、正しいネームで鳴らないか、座標が重ならず、はみ出さないか。面白さは測らない。

    python3 evals/manga/run.py            仕込みと、乱数で作ったネーム200本
    python3 evals/manga/run.py --out 置き場所    乱数のネームを OMNY で書き出す（公式エディタの検査に渡すため）
"""
import copy
import json
from multiprocessing import Pool
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "skills/zenith-engine/scripts"))
NAMES = json.loads((HERE / "names.json").read_text(encoding="utf-8"))
LONG = "あの夜のことを順番に話すと長くなるけれど、まず駅で会った男の顔から思い出してほしいんだ、いいね"


def edits():
    """(元, 何を壊すか, 鳴るべき規則, 壊し方)。検査より先に書いた。"""
    panel = lambda d, p, c: d["pages"][p]["panels"][c]  # noqa: E731
    out = []
    add = lambda name, why, rule, change: out.append((name, why, rule, change))  # noqa: E731
    for name, turns in (("shop", ((0, 2), (2, 2))), ("fight", ((0, 3),))):
        for p, c in turns:
            add(name, f"{p + 1}頁：めくる前のヒキを消す", {"name_hook"}, lambda d, p=p, c=c: panel(d, p, c).pop("hook"))
    add("shop", "ヒキの答えを、同じ頁に置く", {"name_spoiled"}, lambda d: (panel(d, 1, 0).pop("answer"), panel(d, 0, 1).update(answer="包みの中身")))
    add("shop", "ヒキの答えを、隣の頁に置く", {"name_spoiled"}, lambda d: (panel(d, 3, 0).pop("answer"), panel(d, 1, 2).update(answer="父に会えるか")))
    add("fight", "ヒキの答えを、同じ頁に置く", {"name_spoiled"}, lambda d: (panel(d, 1, 0).pop("answer"), panel(d, 0, 1).update(answer="釘の雨をどう防ぐか")))
    for name, p in (("shop", 1), ("shop", 3), ("fight", 1)):
        add(name, f"{p + 1}頁：答えのコマを消す", {"name_unsolved"}, lambda d, p=p: panel(d, p, 0).pop("answer"))
    add("shop", "7コマにする", {"name_crowded"}, lambda d: d["pages"][1]["panels"].extend(copy.deepcopy([dict(size="small", show=s, back=0, things=[s[:2]]) for s in ("雨樋の水", "柱時計の影", "積まれた帳簿")])))
    for name, p, c, n in (("shop", 1, 3, 1), ("shop", 0, 1, 0), ("fight", 1, 2, 0)):
        add(name, f"{p + 1}頁{c + 1}コマ：フキダシ1つに47字", {"name_crowded"}, lambda d, p=p, c=c, n=n: panel(d, p, c)["says"][n].update(text=LONG))
    add("shop", "1コマにフキダシ5つ", {"name_crowded"}, lambda d: panel(d, 1, 3)["says"].extend(dict(who=w, text=t) for w, t in (("ミオ", "どんな人だった"), ("少年", "背の高い、左利きの男だよ"), ("ミオ", "帽子は"))))
    add("fight", "説明が絵のなぞり", {"name_echo"}, lambda d: panel(d, 0, 1).update(says=[dict(text="リクは台車ですべり抜ける", how="tell")]))
    add("shop", "説明が絵のなぞり", {"name_echo"}, lambda d: panel(d, 2, 0).update(says=[dict(text="傘もつかまずに夜の街を走るミオ", how="tell")]))
    add("shop", "台詞が絵のなぞり", {"name_echo"}, lambda d: panel(d, 3, 0).update(says=[dict(who="ミオ", text="誰もいないホームだ。赤い尾灯が遠ざかる", how="heart")]))
    add("fight", "台詞が絵のなぞり", {"name_echo"}, lambda d: panel(d, 1, 1).update(says=[dict(who="リク", text="箱に釘が突き刺さるぞ", how="away")]))
    for name, p in (("shop", 1), ("fight", 1), ("shop", 2)):
        add(name, f"{p + 1}頁：全部、胸から上", {"name_same_cut"}, lambda d, p=p, who={"shop": "ミオ", "fight": "リク"}[name]: [c.update(who=[dict(name=who, cut="bust")]) for c in d["pages"][p]["panels"][-3:]])
    add("shop", "場所が変わったのに、手だけのコマで始める", {"name_lost_place"}, lambda d: (panel(d, 3, 0).update(back=0, who=[dict(name="ミオ", cut="face")]), panel(d, 3, 1).update(back=0, who=[dict(name="ミオ", cut="hand")]), panel(d, 3, 2).update(who=[])))
    add("shop", "場所が変わったのに、背景が無い", {"name_lost_place"}, lambda d: (panel(d, 2, 0).update(back=0), panel(d, 2, 1).update(back=0)))
    add("fight", "始まりに、場所の分かる絵が無い", {"name_lost_place"}, lambda d: (panel(d, 0, 0).update(back=0), panel(d, 0, 1).update(back=0)))
    for name, p, c, n in (("shop", 0, 1, 0), ("shop", 1, 3, 0), ("shop", 1, 3, 1), ("fight", 0, 2, 0), ("fight", 1, 0, 0), ("fight", 1, 2, 0)):
        add(name, f"{p + 1}頁{c + 1}コマ：台詞を1つ落とす", {"name_lost_line"}, lambda d, p=p, c=c, n=n: panel(d, p, c)["says"].pop(n))
    for name, p, c, n, who in (("shop", 1, 3, 0, "少年"), ("shop", 0, 1, 0, "少年"), ("fight", 0, 2, 0, "リク"), ("fight", 1, 2, 0, "ガロ")):
        add(name, f"{p + 1}頁{c + 1}コマ：台詞の主を取り違える", {"name_wrong_speaker"}, lambda d, p=p, c=c, n=n, who=who: panel(d, p, c)["says"][n].update(who=who))
    for name, p in (("shop", 3), ("fight", 0)):
        add(name, f"{p + 1}頁の見開きに、大きいコマが無い", {"name_flat"}, lambda d, p=p: [c.update(size="mid") for q in {p, p ^ 1 if p else p} if q < len(d["pages"]) for c in d["pages"][q]["panels"]])
    return out


def dice(seed):
    """乱数のネーム。大きさ、人数、字数を、ありそうな範囲の端まで振る。"""
    r = random.Random(seed)
    people, words = ["ハル", "ナツメ", "老人", "店の女"], "鍵 約束 今夜 橋の下 手紙 隣の町 あの人 三番目の扉".split()
    ends = ["を忘れるな", "はどこだ", "なら、もう無いよ", "だけは渡せない。何があってもだ", "って、本当だったのか……", "！", "を持って逃げろ、早く！", "のことを、まだ誰にも話していないんだ"]
    pages = []
    for _ in range(r.randint(2, 4)):
        panels, chars = [], 0
        for _ in range(r.choice([1, 2, 3, 4, 4, 5, 5, 6])):
            who = r.sample(people, r.choice([0, 1, 1, 1, 2, 2, 3]))
            says = []
            for _ in range(r.choice([0, 1, 1, 2, 2, 3])):
                text = r.choice(words) + r.choice(ends)
                if chars + len(text) <= 130:
                    chars += len(text)
                    how = r.choice("plain plain plain shout roar whisper weak heart away tell sound sign".split())
                    says.append(dict(text=text, how=how, **({"who": r.choice(who or people)} if how not in ("tell", "sound", "sign") else {})))
            panels.append(dict(size=r.choice(["big", "mid", "mid", "small"]), show="何かが起きる", who=[dict(name=w, cut=r.choice("full waist bust face hand foot part".split())) for w in who],
                               things=r.sample(["鍵束", "封筒"], r.choice([0, 0, 1])), back=r.randint(0, 2), place=r.choice(["橋", "店"]), says=says, slant=r.random() < .3, bleed=r.random() < .3))
        pages.append(dict(panels=panels))
    return dict(title=f"乱数{seed}", pages=pages)


def corners(p):
    return p.get("points") or [[p["x"], p["y"]], [p["x"] + p["w"], p["y"]], [p["x"] + p["w"], p["y"] + p["h"]], [p["x"], p["y"] + p["h"]]]


def inside(x, y, points):
    """凸な多角形の中か、縁の上か。"""
    side = [(b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]) for a, b in zip(points, points[1:] + points[:1])]
    return all(s >= -1e-6 for s in side) or all(s <= 1e-6 for s in side)


def cross(a, b):
    return min(a["x"] + a["w"], b["x"] + b["w"]) > max(a["x"], b["x"]) and min(a["y"] + a["h"], b["y"] + b["h"]) > max(a["y"], b["y"])


def geometry(page):
    """置き方の誤り。置く側のコードは使わず、出てきた座標だけを見る。"""
    out = []
    for n, p in enumerate(page):
        c = corners(p)
        out += [f"コマ{n + 1}が紙の外"] if not all(0 <= x <= 210 and 0 <= y <= 297 for x, y in c) else []
        for q in page[n + 1:]:
            d = corners(q)
            # 凸な形どうしは、どれかの辺で分けられれば重なっていない。
            apart = any(all((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]) <= 1e-6 for x, y in t) for s, t in ((c, d), (d, c)) for a, b in zip(s, s[1:] + s[:1]))
            out += [f"コマ{n + 1}が、ほかのコマと重なる"] if not apart else []
        heads = [dict(f, h=f["h"] / 3) for f in p["figures"] if f.get("cut") in ("full", "waist", "bust", "face")]
        for kind in ("figures", "boxes"):
            for i, b in enumerate(p[kind]):
                out += [f"コマ{n + 1}の{kind}がはみ出す"] if not all(inside(x, y, c) for x in (b["x"], b["x"] + b["w"]) for y in (b["y"], b["y"] + b["h"])) else []
                out += [f"コマ{n + 1}の{kind}どうしが重なる"] if any(cross(b, o) for o in p[kind][i + 1:]) else []
        out += [f"コマ{n + 1}のフキダシが顔に重なる"] if any(cross(b, h) for b in p["boxes"] for h in heads) else []
    return out


def one(seed):
    from zenith_engine.manga import book, out, page
    doc = dice(seed)
    laid = page.lay(book.read(doc))
    tight = [p for p in laid if isinstance(p, dict)]
    return len(tight), [f"{seed}：{x}" for p in laid if not isinstance(p, dict) for x in geometry(p)], out.omny(doc["title"], book.read(doc), laid) if not tight else None


def main(quiet=False, count=200):
    from zenith_engine.manga import check
    hit = more = 0
    rows = edits()
    for name, why, want, change in rows:
        doc = copy.deepcopy(NAMES[name]["name"])
        change(doc)
        got = {f["rule"] for f in check.report(doc, NAMES[name]["source"])[0]}
        hit, more = hit + (want <= got), more + len(got - want)
        if got != want and not quiet:
            print(f"  {name}　{why}　鳴るべき {sorted(want)}　鳴った {sorted(got)}")
    false = [(k, f["rule"], f["detail"]) for k, v in NAMES.items() for f in check.report(v["name"], v["source"])[0]]
    with Pool(4) as pool:
        drawn = pool.map(one, range(count), chunksize=5)
    bad = [x for _, xs, _ in drawn for x in xs]
    tight = sum(n for n, _, _ in drawn)
    if not quiet:
        for x in [*false, *bad[:10]]:
            print("  誤報か誤り：", x)
    print(f"仕込みの検出 {hit}/{len(rows)}　余計 {more}　正しいネームでの誤報 {len(false)}（{len(NAMES)}本）　乱数{count}本：重なりとはみ出し {len(bad)}　入りきらず止めた頁 {tight}")
    return hit, len(rows), len(false), len(bad), tight, drawn


if __name__ == "__main__":
    drawn = main()[-1]
    if "--out" in sys.argv:
        box = Path(sys.argv[sys.argv.index("--out") + 1])
        box.mkdir(parents=True, exist_ok=True)
        for n, (_, _, text) in enumerate(drawn):
            if text:
                (box / f"{n}.omny.yaml").write_text(text, encoding="utf-8")
