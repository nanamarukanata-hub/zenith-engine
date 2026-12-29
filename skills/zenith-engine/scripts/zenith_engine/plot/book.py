"""筋の案の形と、機械で分かる弱さ。面白さは測らない。落とすのは、読む前から駄目だと分かる案だけ。"""
import re

from ..base import ident, norm, require, shape, strings, text

LEAST, OBVIOUS, RULES, PITCH = 4, 3, 2, 130

# 敵が自分から崩れる筋。主人公が勝ったことにならない。
BLUNDER = re.compile(r"挑発|あお(?:っ|ら|り|る)|煽|怒らせ|逆上|頭に血|油断|慢心|侮っ|見くび|気を取られ|うっかり|力を使い果た|使い切っ|勝ち誇")
LUCK = re.compile(r"偶然|たまたま|運よく|運良く|なぜか|奇跡|都合よく|急に(?:目覚|覚醒|力)|(?:力|能力|才能)が?(?:目覚め|覚醒)|眠っていた力|怒りで|思いの強さ|愛の力")

RULE = {
    "few_plans": ("error", f"案は{LEAST}つ以上、先に思い浮かぶ筋（obvious）は{OBVIOUS}つ以上要る。"),
    "many_rules": ("error", f"読者に覚えてもらう決まりが{RULES}つを超えている。1つに絞れるまで設定を減らす。"),
    "long_pitch": ("warn", f"2文・{PITCH}字で話せていない。人に話す時の言い方で書き直し、入らない設定は捨てる。"),
    "smooth": ("error", "予想の外れる所（but）が1つも無い。"),
    "unearned": ("error", "外れ方が、前に見せた物で説明できない。答えになる物を、前の段の shows に、笑いか不便か用事として置く。"),
    "idle_foe": ("error", "相手が、主人公の手を一度もつぶしていない。相手が一番賢く動いた時の手を1つ決め、stops に、どの段をつぶすかを書く。"),
    "foe_blunder": ("error", "相手の失敗（挑発に乗る、油断、力の使い切り）で勝っている。相手が賢いままでも負ける筋にする。"),
    "luck": ("error", "運か、急に出た力で解けている。前に見せた物で解く。"),
    "passive_end": ("error", "最後に動くのが主人公ではない。損を承知で、本人に選ばせる。"),
    "no_cost": ("warn", "最後の選択で失う物（cost）が無い。"),
    "obvious": ("warn", "使わないと決めた筋と、よく似ている。"),
    "twins": ("warn", "ほかの案と、外れ方がほとんど同じ。別の案にする。"),
}


def read(doc):
    """設計役の返事。→ {id: 案}。番号は1から数える。"""
    shape(doc, "plans", "obvious kind", "筋の案")
    strings(doc.get("obvious", []), "obvious")
    require(doc.get("kind", "plain") in ("plain", "battle"), "kind は plain か battle")
    require(isinstance(doc["plans"], list) and doc["plans"], "plans が空")
    out = {}
    for p in doc["plans"]:
        shape(p, "id pitch hero wants loses steps end", "foe rules cost note", "案")
        key = "案 " + ident(p["id"], "案の id")
        require(p["id"] not in out, f"{key} が2つある")
        for k in ("pitch", "hero", "wants", "loses", "end"):
            text(p[k], f"{key}：{k}")
        strings(p.get("rules", []), key + "：rules")
        require(isinstance(p["steps"], list) and len(p["steps"]) >= 3, f"{key}：steps は3段以上")
        for n, s in enumerate(p["steps"], 1):
            at = f"{key} の{n}段目"
            shape(s, "who do", "but shows uses stops", at)
            text(s["who"], at)
            text(s["do"], at)
            if s.get("but"):
                text(s["but"], at)
            strings(s.get("shows", []), at + "：shows")
            strings(s.get("uses", []), at + "：uses")
            require("stops" not in s or type(s["stops"]) is int and 1 <= s["stops"] < n, f"{at}：stops は、つぶす相手の段の番号（前の段だけ）")
        out[p["id"]] = p
    return out


def pairs(value):
    """漢字とカタカナの2字並び（1字だけの語は、その字）。言い回しの違いに引きずられずに、中身の近さを見る。"""
    solid = re.sub(r"[^一-龠々ァ-ヴーa-z0-9]+", " ", norm(value))
    return {w[i:i + 2] for w in solid.split() for i in range(max(1, len(w) - 1))}


def close(a, b, least=4):
    a, b = pairs(a), pairs(b)
    return len(a & b) / min(len(a), len(b)) if min(len(a), len(b)) >= least else 0.0


def turns(plan):
    return [n for n, s in enumerate(plan["steps"], 1) if s.get("but")]


def twist(plan):
    return " ".join([*(s["but"] for s in plan["steps"] if s.get("but")), plan["end"]])


def inspect(doc):
    """→ {案の id: [(規則, 段, 詳しく)]}。"" は、案の全体への指摘。"""
    plans, found = read(doc), {}

    def add(key, rule, step=None, detail=""):
        found.setdefault(key, []).append(dict(rule=rule, severity=RULE[rule][0], step=step, detail=detail, fix=RULE[rule][1]))

    if len(plans) < LEAST or len(doc.get("obvious", [])) < OBVIOUS:
        add("", "few_plans", detail=f"案{len(plans)}・先に思い浮かぶ筋{len(doc.get('obvious', []))}")
    past = []
    for key, p in plans.items():
        found.setdefault(key, [])
        if len(p.get("rules", [])) > RULES:
            add(key, "many_rules", detail=f"{len(p['rules'])}つ")
        if len(p["pitch"]) > PITCH or len(re.findall(r"[。！？!?]+", p["pitch"].rstrip("。！？!?"))) > 1:
            add(key, "long_pitch", detail=f"{len(p['pitch'])}字")
        seen, foe = set(), p.get("foe")
        for n, s in enumerate(p["steps"], 1):
            if s.get("but"):
                missing = [u for u in s.get("uses", []) if u not in seen]
                if missing or not s.get("uses"):
                    add(key, "unearned", n, f"前に出ていない物：{'・'.join(missing)}" if missing else "uses が空")
            elif [u for u in s.get("uses", []) if u not in seen]:
                add(key, "unearned", n, "前に出ていない物：" + "・".join(u for u in s["uses"] if u not in seen))
            seen |= set(s.get("shows", []))
            line = s["do"] + " " + s.get("but", "")
            if foe and BLUNDER.search(line):
                add(key, "foe_blunder", n, BLUNDER.search(line)[0])
            if LUCK.search(line):
                add(key, "luck", n, LUCK.search(line)[0])
        if not turns(p):
            add(key, "smooth")
        if foe and not any(s["who"] == foe and "stops" in s and p["steps"][s["stops"] - 1]["who"] != foe for s in p["steps"]):
            add(key, "idle_foe")
        if p["steps"][-1]["who"] != p["hero"]:
            add(key, "passive_end", len(p["steps"]), p["steps"][-1]["who"])
        if not p.get("cost"):
            add(key, "no_cost")
        near = max(doc.get("obvious", []), key=lambda o: close(o, twist(p)), default="")
        if close(near, twist(p)) >= 0.5:
            add(key, "obvious", detail=near)
        same = next((k for k, t in past if close(t, twist(p)) >= 0.6), None)
        if same:
            add(key, "twins", detail=same)
        past.append((key, twist(p)))
    return found


def sound(doc):
    """誤りの無い案の id。"""
    found = inspect(doc)
    return [k for k in read(doc) if not any(f["severity"] == "error" for f in found[k])]


def opening(plan):
    """最初に予想が外れる所の手前まで。結末を当てさせる役には、ここだけを見せる。"""
    first = turns(plan)
    return plan["steps"][:first[0] - 1] if first else plan["steps"]


def show(plan, whole=True):
    out = [f"- 主人公：{plan['hero']}　したいこと：{plan['wants']}　しくじると：{plan['loses']}"]
    out += [f"- 相手：{plan['foe']}"] if plan.get("foe") else []
    out += [f"- 決まり：{r}" for r in plan.get("rules", [])]
    out += [f"- 話：{plan['pitch']}"] if whole else []
    for n, s in enumerate(plan["steps"] if whole else opening(plan), 1):
        out.append(f"  {n}. {s['who']}：{s['do']}" + (f"　ところが、{s['but']}" if s.get("but") else "") + (f"（{s['stops']}の手をつぶす）" if whole and "stops" in s else "")
                   + (f"〔ここで見せておく：{'・'.join(s['shows'])}〕" if whole and s.get("shows") else ""))
    if whole:
        out += [f"- 終わり：{plan['end']}"] + ([f"- 払う物：{plan['cost']}"] if plan.get("cost") else [])
    return out
