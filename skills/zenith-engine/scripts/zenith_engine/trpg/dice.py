"""判定の書式。オンラインの卓で広く使われる BCDice が、そのまま読める形で書く。

ここにある書式は、どれも本物の BCDice に通して確かめた（evals/trpg/dice.rb）。BCDice 本体は同梱していない。
{v} は人物の値、{t} は目標値、{n} はダイスの数。under は「値以下なら成功」の仕組みで、目標値が要らない。
"""
import re
import unicodedata

SYSTEMS = {
    "Cthulhu": dict(name="クトゥルフ神話TRPG", roll="CCB<={v}", levels=dict(hard="CCB<={v}/2"), top=99),
    "Cthulhu7th": dict(name="新クトゥルフ神話TRPG", roll="CC<={v}", levels=dict(hard="CC<={v}h", extreme="CC<={v}e"), top=99),
    "Emoklore": dict(name="エモクロアTRPG", roll="{n}DM<={v}", top=10),
    "DungeonsAndDragons5": dict(name="ダンジョンズ＆ドラゴンズ第5版", roll="AR+{v}>={t}"),
    "SwordWorld2.5": dict(name="ソード・ワールド2.5", roll="2D6+{v}>={t}"),
    "SwordWorld2.0": dict(name="ソード・ワールド2.0", roll="2D6+{v}>={t}"),
    "DoubleCross": dict(name="ダブルクロス", roll="{n}DX+{v}>={t}"),
    "ShinobiGami": dict(name="シノビガミ", roll="SG>={t}"),
    "Insane": dict(name="インセイン", roll="2D6>={t}"),
    "DiceBot": dict(name="システムの指定なし", roll="2D6+{v}>={t}"),
}
LABEL = re.compile(r"\{([^{}]+)\}")
ROLL = re.compile(r"^s?[\d+\-*/()]*[a-z]{1,4}[\da-z+\-*/()<>=@#\[\],.]*$", re.I)
ROLLS = re.compile(r"[<>]=|\dd\d", re.I)


def head(line):
    """判定の行なら、BCDice が読む所（最初の空きまで）と、読める形に直した物。台詞なら None。"""
    clean = unicodedata.normalize("NFKC", line.strip()).replace("≧", ">=").replace("≦", "<=")
    first = re.split(r"[\s【]", clean, maxsplit=1)[0]
    bare = LABEL.sub("1", first)
    if not (ROLL.match(bare) and ROLLS.search(bare)):
        return None
    raw = re.split(r"\s", line.strip(), maxsplit=1)[0]
    rest = clean[len(first):].strip()
    return dict(raw=raw, first=first, fixed=first + (f" {rest}" if rest else ""), fine=raw == first)


def command(system, roll, label, target=None, level=None, dice=None):
    """1回の判定。label は駒の値の名前（{目星} の形で駒から読む）。目標値を省くと、出目だけを振る。"""
    form = roll or SYSTEMS[system]["roll"]
    form = SYSTEMS.get(system, {}).get("levels", {}).get(level, form) if level else form
    if target is None:
        form = re.sub(r"[<>]=\{t\}", "", form)
    out = form.replace("{v}", "{%s}" % label).replace("{t}", str(target)).replace("{n}", str(dice or 1))
    return f"{out} 【{label}】"


def under(system, roll):
    return "{t}" not in (roll or SYSTEMS.get(system, {}).get("roll", "{t}"))
