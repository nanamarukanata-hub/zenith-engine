"""ネームの返事を読む。書くのは、コマの大きさと、何を見せるかだけ。"""
from ..base import require, shape, text

SIZES = {"big": 5, "mid": 3, "small": 2}
CUTS = {"full": "全身", "waist": "腰から上", "bust": "胸から上", "face": "顔", "hand": "手", "foot": "足", "part": "体の一部"}
FACED = ("full", "waist", "bust", "face")
HOWS = {"plain": "ふつう", "heart": "心の声", "shout": "叫び", "roar": "絶叫", "whisper": "ささやき", "weak": "弱い声", "away": "コマの外の声", "tell": "説明", "sound": "書き文字", "sign": "看板や画面の文字"}
VOICED = ("plain", "heart", "shout", "roar", "whisper", "weak", "away")


def panel(raw, where):
    shape(raw, "size show", "who things place back says hook answer slant bleed", where)
    require(raw["size"] in SIZES, f"{where}：size は {'・'.join(SIZES)}")
    out = dict(size=raw["size"], show=text(raw["show"], f"{where} show"), place=str(raw.get("place") or ""), hook=str(raw.get("hook") or ""), answer=str(raw.get("answer") or ""),
               slant=raw.get("slant") is True, bleed=raw.get("bleed") is True, back=raw.get("back", 0))
    require(out["back"] in (0, 1, 2) and type(out["back"]) is int, f"{where}：back は 0・1・2")
    for key in ("who", "things", "says"):
        require(isinstance(raw.get(key, []), list), f"{where}：{key} は配列")
    out["who"] = [dict(name=text(shape(w, "name cut", where=f"{where} who")["name"], where), cut=w["cut"]) for w in raw.get("who", [])]
    require(all(w["cut"] in CUTS for w in out["who"]), f"{where}：cut は {'・'.join(CUTS)}")
    require(len({w["name"] for w in out["who"]}) == len(out["who"]), f"{where}：同じ人物が2度いる")
    require(len(out["who"]) <= 4, f"{where}：1コマの人物は4人まで。群衆は show に書く")
    out["things"] = [text(t, where) for t in raw.get("things", []) if t not in {w["name"] for w in out["who"]}]
    out["says"] = []
    for s in raw.get("says", []):
        shape(s, "text", "who how", f"{where} says")
        how = s.get("how", "plain")
        require(how in HOWS, f"{where}：how は {'・'.join(HOWS)}")
        require(how not in VOICED or s.get("who"), f"{where}：「{str(s['text'])[:12]}」に who が要る")
        # コマの中にいる人の声は、外の声ではない。体の一部だけが見えている人は、外の声として置く。
        seen = {w["name"]: w["cut"] for w in out["who"]}.get(s.get("who"))
        how = "plain" if how == "away" and seen else how
        out["says"].append(dict(text="".join(text(s["text"], where).split("\n")).strip(), how="away" if how == "plain" and not seen else how, who=s["who"] if how in VOICED else ""))
    return out


def read(doc):
    """→ [[コマ, …], …]。場所は、書かれていなければ、前のコマから引き継ぐ。"""
    require(isinstance(doc, dict) and isinstance(doc.get("pages"), list) and doc["pages"], "pages の配列が要る")
    require(len(doc["pages"]) <= 200, "1度に組めるのは200頁まで")
    pages, place = [], ""
    for n, p in enumerate(doc["pages"], 1):
        require(isinstance(p, dict) and isinstance(p.get("panels"), list) and p["panels"], f"{n}頁：panels が要る")
        row = [panel(raw, f"{n}頁{k}コマ") for k, raw in enumerate(p["panels"], 1)]
        for c in row:
            place = c["place"] = c["place"] or place
        pages.append(row)
    return pages


def spread(n):
    """見開きの番号。縦書きの本は右綴じで、1頁が左に来るので、2・3頁、4・5頁が並ぶ。"""
    return n // 2
