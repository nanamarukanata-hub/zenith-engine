"""原作資料から、この場面に要る分だけを抜き出す。時点より先のことと、視点人物が知らないことは、中身を出さず件数だけにする。"""
from collections import Counter

from ..base import require
from ..lang.lexicon import Lexicon
from ..recall.index import Index
from .book import FIRM, GRADE

NEAR = 8        # 場面に近い出来事を、いくつまで出すか


def usable(lore, row, pov=None):
    """作中の事実として、いま視点人物が使ってよい行か。IF は、その版を選んだ時だけ使える。"""
    fit = row.grade in FIRM or row.grade == "if" and row.ver and row.ver == lore.ver.get(row.work)
    return fit and lore.phase(row) == "now" and (pov is None or lore.aware(row, pov))


def person(lore, who, cast=(), pov=None, skip=()):
    """1人分の行。skip は、作品の人物表で決まっているので出さない項目（呼び方・一人称）。"""
    get = lambda kind: [r for r in lore.get(kind, who=who) if usable(lore, r, pov)]  # noqa: E731
    near = [w for w in cast if w != who]
    out = []

    def add(title, rows, sep="、"):
        if rows:
            out.append(f"{title}：{sep.join(dict.fromkeys(rows))}")

    add("人物", [r.text for r in get("person") if r.text], "／")
    if "一人称" not in skip and lore.self[who]:
        add("一人称", sorted(lore.self[who]))
    if "呼び方" not in skip:
        calls = sorted(get("call"), key=lambda r: r.to not in near)
        add("呼び方", [f"{lore.name(r.to)}を「{r.say}」" for r in calls if r.to in near or not near][:12])
    add("関係", [f"{lore.name(r.to)}は{r.say}" + (f"（{r.note}）" if r.note else "") for r in get("tie") if r.to in near or not near][:12])
    add("使える力", [r.say + (f"（{r.text}）" if r.text else "") + (f"。限界：{r.limit}" if r.limit else "") for r in get("power")], "／")
    add("決まっていること", [f"{r.attr}は{r.say}" for r in get("fact")][:12])
    add("しないこと", [r.text for r in get("never")])
    return out


def events(lore, cast=(), pov=None, scene="", count=NEAR, lexicon=None):
    """この場面に近い出来事。場面の説明が無ければ、出る人物の、新しいものから。"""
    rows = {r.id: r for r in lore.get("event") if usable(lore, r, pov) and not r.words}
    ask = " ".join([scene, *(lore.name(w) for w in cast)])
    found = [rows[k] for k, _ in Index({k: r.text for k, r in rows.items()}, lexicon or Lexicon()).search(ask, count)] if rows and ask.strip() else []
    if not scene.strip():
        found = sorted((r for r in rows.values() if not cast or any(w in cast for w, *_ in lore.named(r.text))), key=lambda r: r.at or ())[-count:]
    return sorted(found, key=lambda r: (r.work, r.at or ()))


def shut(lore, who, pov=None):
    """伏せた行の数。中身は出さない。"""
    out = Counter()
    for r in lore.rows:
        phase = lore.phase(r)
        if phase == "off" or r.kind not in ("event", "power", "fact", "call", "tie", "person"):
            continue
        if phase == "later":
            out["この時点より先"] += 1
        elif phase == "unsure":
            out["もう起きたか決められない"] += 1
        elif r.grade not in FIRM and not usable(lore, r):
            out[f"事実として使えない（{GRADE.get(r.grade, r.grade)}）"] += 1
        elif phase == "now" and pov is not None and not lore.aware(r, pov):
            out["視点人物が知らない"] += 1
    return out


def bundle(lore, who, pov=None, scene="", count=NEAR, lexicon=None):
    """AI がそのまま読む形。"""
    require(who, "--who に、場面に出る人物を書く。何度でも書ける")
    cast = [lore.person(w) for w in who]
    lost = [w for w, key in zip(who, cast, strict=True) if key not in lore.home and not lore.get("person", None, who=key)]
    require(not lost, f"資料にいない人物：{'、'.join(lost)}")
    pov = lore.person(pov) if pov else None
    out = ["# 作品知識の束", "", "ここにあることだけを、作中の事実として使う。無いことは推測になるので、断定せず、作者に聞く。", ""]
    for title, when, ver in lore.works():
        out.append(f"- 『{title}』" + (f"{ver}　" if ver else "") + (f"{when} の時点まで" if when else "時点の指定なし。先の出来事も混ざるので、時点を決めてから使う"))
    for key in dict.fromkeys(cast):
        out += ["", f"## {lore.name(key)}（{lore.home.get(key, '')}）" + ("　＝視点人物" if key == pov else ""), *(f"- {x}" for x in person(lore, key, cast, pov) or ["この時点で使える行が無い"])]
    near = events(lore, cast, pov, scene, count, lexicon)
    if near:
        out += ["", "## この場面に近い出来事", *(f"- {r.when or '時点なし'}　{r.text}（{'・'.join(x for x in (r.work, r.label()) if x)}）" for r in near)]
    hidden = shut(lore, cast, pov)
    if hidden:
        out += ["", "## 伏せた行", "- " + "、".join(f"{k} {n}件" for k, n in hidden.items()) + "。中身を推測して書かない"]
    return "\n".join(out) + "\n"


def find(lore, query, limit=10, lexicon=None):
    """言葉で引く。先の出来事も出すので、書く役には見せない。"""
    docs = {r.id: " ".join(filter(None, [lore.name(r.who), lore.name(r.to), r.attr, r.say, r.text, r.limit, r.note])) for r in lore.rows}
    rows = {r.id: r for r in lore.rows}
    phase = {"now": "いま使える", "later": "まだ先", "past": "もう終わった", "off": "選んだ版ではない", "unsure": "決められない"}
    return [{"種類": KIND[rows[k].kind], "内容": plain(lore, rows[k]), "時点": rows[k].when or "—", "いま": phase[lore.phase(rows[k])], "根拠": f"{rows[k].work}・{rows[k].label()}", "id": k}
            for k, _ in Index(docs, lexicon or Lexicon()).search(query, limit)]


KIND = {"person": "人物", "call": "呼び方", "tie": "関係", "power": "能力", "event": "出来事", "fact": "属性", "never": "禁じ手"}


def plain(lore, r):
    """1行を、読める文にする。"""
    who, to = lore.name(r.who), lore.name(r.to)
    return {"person": f"{who}：{r.text}", "call": f"{who}は{to}を「{r.say}」と呼ぶ", "tie": f"{who}から見て、{to}は{r.say}", "power": f"{who}の「{r.say}」" + (f"：{r.text}" if r.text else "") + (f"（限界：{r.limit}）" if r.limit else ""),
            "event": r.text, "fact": f"{who}の{r.attr}は{r.say}", "never": f"{who}は、{r.text}"}[r.kind]
