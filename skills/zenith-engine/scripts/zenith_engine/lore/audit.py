"""資料どうしの食い違いと、足りない所を調べる。本文は要らない。"""
from collections import defaultdict
from itertools import combinations

from ..base import norm
from ..lang.kana import numbers
from ..lang.lexicon import Lexicon
from ..store.timeline import END
from . import mention as m
from .book import FIRM, GRADE

# 向きのある関係。同じ語が両方の向きに付いていれば、どちらかが逆。
FACING = [("上官", "部下"), ("上司", "部下"), ("先輩", "後輩"), ("師匠", "弟子"), ("師", "弟子"), ("兄", "弟妹"), ("姉", "弟妹"), ("父", "子娘息子"), ("母", "子娘息子"),
          ("主", "従者"), ("主人", "使用人"), ("雇い主", "雇われ"), ("先生", "生徒"), ("教師", "生徒"), ("飼い主", "飼い猫"), ("飼い主", "飼い犬"), ("保護者", "被保護者")]
SIDED = {a for a, _ in FACING} | {b for _, b in FACING} | set("弟 妹 娘 息子".split())


def value(text):
    """「16歳」と「十六歳」を同じ値にする。"""
    found = numbers(text)
    return tuple((n, u) for n, u, *_ in found) if found else norm(text)


def overlap(a, b):
    """2つの行の、使える時期が重なるか。"""
    return (a.at or ()) <= (*(b.until or ()), END) and (b.at or ()) <= (*(a.until or ()), END)


def versions(a, b):
    """同じ版の話として比べてよいか。片方に版が無ければ、比べる。"""
    return not (a.ver and b.ver and norm(a.ver) != norm(b.ver))


def same(a, b, lore, lexicon):
    """2つの出来事の文が、同じ事を言っているか。少ないほうの部品が、ほとんど相手にもある。"""
    one, two = m.units(a.text, lore, lexicon), m.units(b.text, lore, lexicon)
    few, many = sorted((one, two), key=lambda us: sum(u.weight for u in us))
    total = sum(u.weight for u in few)
    shared = [u for u in few if any(u.kind == v.kind == "who" and u.word == v.word or u.kind != "who" and v.kind != "who" and u.keys & v.keys for v in many)]
    verbs = [u for u in few if u.kind in ("verb", "core")]
    return total and sum(u.weight for u in shared) / total >= .85 and (not verbs or verbs[-1] in shared) and any(u.kind != "who" for u in shared)


def clashes(lore, lexicon=None):
    """[(規則の内訳, 説明, 行のID…)]。"""
    lexicon, out = lexicon or Lexicon(), []
    firm = [r for r in lore.rows if r.grade in FIRM and lore.phase(r) != "off"]
    groups = defaultdict(list)
    for r in firm:
        slot = {"fact": (r.who, norm(r.attr)), "power": (r.who, norm(r.say)), "call": (r.who, r.to), "tie": (r.who, r.to)}.get(r.kind)
        if slot:
            groups[(r.kind, r.work, *slot)].append(r)

    def say(kind, a, b, why):
        out.append((kind, f"{why}　{a.id}（{a.label()}）と {b.id}（{b.label()}）", a.id, b.id))

    for (kind, *_), rows in groups.items():
        for a, b in combinations(rows, 2):
            if not versions(a, b):
                continue
            who, to = lore.name(a.who), lore.name(a.to)
            if kind == "fact" and overlap(a, b) and value(a.say) != value(b.say):
                say("値", a, b, f"{who}の{a.attr}が「{a.say}」と「{b.say}」")
            elif kind == "power" and a.at != b.at and a.at and b.at:
                say("時点", a, b, f"{who}の「{a.say}」が使えるのは、{a.when}からと{b.when}から")
            elif kind == "call" and a.say == b.say and a.at != b.at and a.at and b.at:
                say("時点", a, b, f"{who}が{to}を「{a.say}」と呼ぶのは、{a.when}からと{b.when}から")
            elif kind == "call" and a.say != b.say and (a.until or b.until) and overlap(a, b):
                say("時期", a, b, f"{who}が{to}を、同じ時期に「{a.say}」とも「{b.say}」とも呼ぶ")
            elif kind == "tie" and overlap(a, b) and any({a.say, b.say} in ({x, y}, {y, x}) for x, y in FACING):
                say("向き", a, b, f"{to}が{who}の「{a.say}」とも「{b.say}」とも書いてある")
    ties = [r for r in firm if r.kind == "tie" and r.say in SIDED]
    for a, b in combinations(ties, 2):
        if (a.who, a.to) == (b.to, b.who) and a.say == b.say and a.work == b.work and versions(a, b) and overlap(a, b):
            say("向き", a, b, f"{lore.name(a.who)}と{lore.name(a.to)}が、互いに相手を「{a.say}」と書いている")
    events = [r for r in firm if r.kind == "event" and not r.words]
    for a, b in combinations(events, 2):
        if a.work == b.work and a.at and b.at and a.at != b.at and a.at[:len(b.at)] != b.at and b.at[:len(a.at)] != a.at and versions(a, b) and same(a, b, lore, lexicon):
            say("時点", a, b, f"同じ出来事が{a.when}と{b.when}にある：{a.text}")
    for r in firm:
        for who in {r.who, r.to, *(w for w, *_ in lore.named(r.text) if r.kind == "event")} - {""}:
            debut, row = lore.debut(who), next((p for p in lore.get("person", None, who=who)), None)
            if r.kind in ("event", "call", "tie") and r.at and debut and row and row.work == r.work and (*r.at, END) < debut and not r.known:
                say("登場前", r, row, f"{lore.name(who)}の初登場は{row.when}なのに、{r.when}に出ている：{r.text or r.say}")
    for a in lore.rows:
        for b in lore.rows:
            if a.grade == "dropped" and b.grade in FIRM and a.kind == b.kind and a.work == b.work and (a.who, a.to, norm(a.attr), norm(a.say)) == (b.who, b.to, norm(b.attr), norm(b.say)) \
                    and a.say and versions(a, b):
                say("区分", a, b, f"「{a.say}」が、廃棄と{GRADE.get(b.grade, b.grade)}の両方にある")
    return out


def audit(lore, lexicon=None):
    """食い違い、根拠の無い公式、読めない時点、区分の無い行の数。"""
    count = defaultdict(int)
    for r in lore.rows:
        count[GRADE.get(r.grade, r.grade)] += 1
    return dict(食い違い=[dict(種類=k, 説明=why) for k, why, *_ in clashes(lore, lexicon)],
                根拠の無い公式=[r.id for r in lore.rows if r.grade == "official" and not r.src], 読めない時点=[dict(行=k, 説明=why) for k, why in lore.troubles],
                知らない区分=sorted({r.grade for r in lore.rows} - GRADE.keys()), 区分ごとの行数=dict(count))
