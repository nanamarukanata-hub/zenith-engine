"""情報の配分。本編だけを読む人が、筋についてこられるか。

サイド、NPC の会話、アイテム文、ボイス、PV は、読まずに進む人がいる。本編の理解に要ることが、そこにしか無い時に知らせる。
"""
from collections import defaultdict

from ..store.card import changes
from ..store.memory import channel
from ..store.timeline import place

NAMES = {"main": "本編", "side": "サイド", "npc": "NPCの会話", "item": "アイテム文", "voice": "ボイス", "pv": "PV"}
WAYS = {
    "side": "本編の外の話。ここだけで始まり、ここだけで片が付く用事を1つ持たせる。本編の理解に欠かせないことは、本編でも言う",
    "npc": "通りすがりに聞く会話。世界の説明ではなく、その人の今日の用事として話させる",
    "item": "物に添える文。作った人か使った人の暮らしを1つだけ見せ、筋の真相は言い切らない",
    "voice": "1本ごとに聞かれる声。前後の台詞が無くても通じるよう、1本に用件を1つだけ入れる",
    "pv": "本編の前に見られる映像。問いと人物の態度だけを見せ、答えは出さない",
}


def told(work, branch=None):
    """読者がその事実を知る場面：事実 → [(位置, 経路, 場面)]。"""
    out, lineage = defaultdict(list), work.lineage(branch)
    for card in work.cards.values():
        if card.get("branch", work.branch) not in lineage:
            continue
        for c in changes(card):
            keys = [c["know"]] if "know" in c and "reader" in c["who"] else [k for k in c.get("use", []) if "secret" not in work.facts[k]]
            for key in keys:
                out[key].append((place(card["at"]), channel(card), card["id"]))
    return out


def laid(work, branch=None):
    """伏線を置いたか触れた場面：伏線 → [(位置, 経路, 場面)]。"""
    out, lineage = defaultdict(list), work.lineage(branch)
    for card in work.cards.values():
        if card.get("branch", work.branch) in lineage:
            for t in card.get("threads", []):
                if t["act"] in ("plant", "touch"):
                    out[t["id"]].append((place(card["at"]), channel(card), card["id"]))
    return out


def aside(rows, at):
    """この位置までに、本編の外でしか出ていなければ、その場面。"""
    past = [r for r in rows if r[0] < at]
    return [r[2] for r in past] if past and all(r[1] != "main" for r in past) else []


def missed(work, card, known=None):
    """本編だけの読者が知らないまま、この場面に来る事実：[(事実, 知れる場面)]。"""
    if channel(card) != "main":
        return []
    known, at = known if known is not None else told(work, card.get("branch")), place(card["at"])
    paid = [work.threads[t["id"]].get("fact") for t in card.get("threads", []) if t["act"] == "pay"]
    wants = dict.fromkeys([*card.get("use", []), *(n for b in card["beats"] for n in b.get("needs", [])), *(k for k in paid if k)])
    begin = {k for k in wants if work.facts[k].get("reader", "secret" not in work.facts[k] and work.facts[k].get("known", ["*"]) == ["*"])}
    return [(k, where) for k in wants if k not in begin for where in [aside(known[k], at)] if where]
