"""書く役へ渡す、声の束。数えた特徴、口癖、場面に合う実際の台詞を、出所つきで1枚にする。"""
from ..base import require
from .pick import pick

FEW = 30        # これより少ない台詞で決めた声は、推測と断る


def share(n, total):
    return f"{n / max(1, total):.0%}"


def firsts(t, top=3):
    return "、".join(f"{w}（{n}回）" for w, n in t["first"].most_common(top))


def habits(book, who, to=(), names=None):
    """数えた特徴を、1行ずつの言葉にする。"""
    t, out = book.traits(who), []
    if t["first"]:
        out.append("一人称：" + firsts(t))
    ends = [(k, n) for k, n in t["ends"].most_common() if k and n >= 2][:5]
    if ends:
        out.append("終わり方：" + "、".join(f"{k} {share(n, t['sentences'])}" for k, n in ends))
    out.append(f"敬体 {t['polite']:.0%}、1行の平均 {t['chars']:.0f}字、！を含む行 {t['exclaim']:.0%}、？ {t['question']:.0%}、… {t['pause']:.0%}")
    own = book.habits(who, to, top=6)
    if own:
        out.append("口癖：" + "、".join(f"「{p}」{n}回" for p, n, _ in own))
    for other in to:
        name, near = (names or {}).get(other) or book.name(other), book.traits(who, other)
        said = book.calls(who).get(other)
        if said:
            out.append(f"{name}の呼び方：" + "、".join(f"「{w}」{n}回" for w, n in said.most_common(3)))
        if near is not t and abs(near["polite"] - t["polite"]) >= .25:
            out.append(f"{name}に話す時は、敬体 {near['polite']:.0%}（{near['lines']}行）")
    return out


def cite(row):
    return "／".join(x for x in (row["work"], row["scene"], row["source"]) if x)


def card(book, who, cast=(), names=None, scene="", mood="", count=8, room=600):
    """1人分。台詞が無ければ None。"""
    rows = book.rows(who)
    if not rows:
        return None
    names = names or {}
    others = [w for w in cast if w != who]
    said = []
    for row, act, before in pick(book, who, cast, scene, others[0] if len(others) == 1 else None, mood, count, room):
        item = dict(act=act, text=row["text"], source=cite(row))
        if before and len(before["text"]) <= 60 and before["work"] not in book.shut:
            item["after"] = f"{before['character']}「{before['text']}」"
        if row.get("mood"):
            item["mood"] = row["mood"]
        said.append(item)
    works = list(dict.fromkeys(r["work"] for r in rows))
    return dict(id=who, name=names.get(who) or book.name(who), lines=len(rows), works=works, habits=habits(book, who, others, names), samples=said,
                closed=[w for w in works if w in book.shut], held=sum(id(r) in book.unsure for r in rows), basis="推測を含む（台詞が少ない）" if len(rows) < FEW else "実際の台詞")


def sheet(cards):
    """AI がそのまま読む形。"""
    out = ["# 声の手本", "", "実際の台詞から数えた特徴と見本。言い回しを写さず、切り出し方・止め方・相手への返し方をまねる。", "見本に無い場面の声は推測になる。推測で書いた所は、作者に伝える。"]
    for c in cards:
        out += ["", f"## {c['name']}（{c['id']}）　{c['lines']}行から。{c['basis']}", *(f"- {h}" for h in c["habits"])]
        if c["closed"]:
            out.append(f"- 見本を出していない作品：{'、'.join(c['closed'])}（商用の作品なので、`zenith rights add --name 作品名 --license … --proof …` の記録が要る）")
        if c["held"]:
            out.append(f"- 見本に出していない台詞：{c['held']}行（いつの台詞かが分からず、先の話かもしれない）")
        out += ["- 見本："] if c["samples"] else []
        for s in c["samples"]:
            out.append(f"  - [{s['act']}] " + (f"{s['after']} → " if "after" in s else "") + f"「{s['text']}」" + (f"（{s['mood']}）" if "mood" in s else "") + f"　— {s['source']}")
    return "\n".join(out) + "\n"


def split(book, who, key, least=5):
    """相手（to）や時点（at）ごとの話し方。"""
    from .profile import traits
    rows, groups = book.rows(who), {}
    for r in rows:
        if r.get(key):
            groups.setdefault(r[key], []).append(r)
    out = []
    for value, mine in sorted(groups.items(), key=lambda g: -len(g[1]) if key == "to" else 0):
        if len(mine) >= least:
            t = traits(mine)
            out.append({"相手" if key == "to" else "時点": book.name(value) if key == "to" else value, "行": t["lines"], "敬体": f"{t['polite']:.0%}", "一人称": firsts(t, 2) or None,
                        "1行の平均": f"{t['chars']:.0f}字"})
    return out


def report(book, who):
    """その人物について数えたことの全部。"""
    t = book.traits(who)
    calls = [dict(相手=book.name(w), 呼び方="、".join(f"{f}（{n}回）" for f, n in c.most_common(4))) for w, c in sorted(book.calls(who).items(), key=lambda x: -sum(x[1].values()))][:12]
    return dict(人物=f"{book.name(who)}（{who}）", 台詞=len(book.rows(who)), 数えた台詞=t["lines"], 作品=list(dict.fromkeys(r["work"] for r in book.rows(who))), 特徴=habits(book, who),
                相手別=split(book, who, "to"), 時期別=split(book, who, "at"), 呼び方=calls, 口癖=[dict(言い方=p, 本人=n, ほかの人=m) for p, n, m in book.habits(who, top=12)],
                確かさ="推測を含む（台詞が少ない）" if t["lines"] < FEW else "実際の台詞", **({"時点": list(book.notes)} if book.notes else {}))


def bundle(book, who, scene="", mood="", count=8, names=None):
    require(who, "--who に、場面に出る人物を書く。何度でも書ける")
    return sheet([card(book, w, who, names, scene, mood, count) for w in who])
