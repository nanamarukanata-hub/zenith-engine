"""年齢の関門と、作品の段階。小説・卓上ゲーム・RP のどこから来ても、同じ所を通る。

性的な場面に出る全員が、正本で18歳以上と確かめられること。設定でも、--force でも外せない。
"""
import re

from .rules import make

STAGES = {"all": "全年齢", "r15": "R15", "adult": "成人向け"}
LOCKED = {"age_gate"}       # 理由を書いても通せない規則
ADULT = 18

# 性的な場面だと分かる語。遠回しの言い方も入れる。見本ではなく、止めるための表。
OPEN = re.compile(
    r"性交|性行為|セックス|(?<![ァ-ヴー])エッチ(?![ァ-ヴー])|えっちな|濡れ場|ベッドシーン|情事の(?:あと|後|最中)|愛撫|絶頂を迎え|同衾|まぐわ|交合|"
    r"(?:体|身体|躰|からだ|肌)を(?:重ね(?:た|て|合|る)|合わせた|許し|許す|求め(?:た|て|合|る))|(?:体|身体)の関係|裸(?:で|のまま)(?:抱き合|絡み|重な)|"
    r"下着を(?:脱が|外し|剥|下ろし|ずらし)|(?:服|着物|帯|ブラウス|シャツ)を(?:脱がせ|脱がし|剥ぎ)|ベッドに押し倒|布団に押し倒|"
    r"(?:夜|一夜)を(?:共に|ともに)し|男女の(?:仲|関係)に|(?:二人|ふたり)は(?:ひとつ|一つ)に(?:なっ|溶け)|(?:抱かせ|抱いて)(?:くれ|ほしい|欲しい|ください)[^、。]{0,6}(?:夜|ベッド|布団)|"
    r"(?:今夜|今晩)[^。]{0,12}(?:抱かれ|抱く|抱きたい)|胸を(?:揉|まさぐ)|(?:太腿|内腿|腿|裾)の(?:内側|奥|間)[をへに](?:撫|這|手|指|触)|夜の相手|体で(?:払|返)", re.I)
# 未成年をさす語。成人の記録や場面に、これが混ざっていたら、年齢の欄より先に疑う。
YOUNG = re.compile(
    r"(?:小|中|高校?)(?:学生|校生|学[一二三四五六]年|[一二三][年の])|高校[一二三]年|(?<!元)女子高生|(?<!元)男子高生|(?<![A-Za-z])J[KSC](?![A-Za-z])|園児|幼稚園児|幼女|少女|少年|幼い|幼子|幼さ|"
    r"児童|未成年|ロリ|ショタ|ランドセル|(?:見た目|外見|姿|体|身体)[はがも][^。]{0,10}(?:子ども|子供|こども|幼)|年端もいか|(?:初等|中等|高等)部|思春期|成人前|大人になる前")
YEARS = re.compile(r"(?<![0-9０-９一二三四五六七八九十百千第])(?:([0-9０-９]{1,2})|(十[一二三四五六七]?|[一二三四五六七八九]))(?:歳|才)(?!月)")
PAST = re.compile(r"(?:幼い|幼少|少年|少女|子ども|子供|(?:[0-9０-９]{1,2}|[一二三四五六七八九十]+)[歳才]|(?:小|中|高)学?生)(?:の)?(?:頃|ころ|時分|時代|時|とき|日)[^。]*|幼い(?:頃|ころ|日)[^。]*")
DIGIT = {c: n for n, c in enumerate("〇一二三四五六七八九")}


def level(text):
    """性的な場面を書いている（書かせようとしている）か。"""
    return bool(OPEN.search(text))


def small(text, past=False):
    """18歳未満をさす語。無ければ None。past なら、昔の話（「幼いころに母を亡くした」）は数えない。"""
    text = PAST.sub("", text) if past else text
    m = YOUNG.search(text)
    if m:
        return m[0]
    for m in YEARS.finditer(text):
        years = int(m[1]) if m[1] else (10 + DIGIT.get(m[2][1:], 0) if m[2][0] == "十" else DIGIT[m[2]])
        if years < ADULT:
            return m[0]
    return None


def record(work, who):
    """その人について、正本に書いてある文を全部。"""
    p, out = work.people[who], []

    def dig(value):
        if isinstance(value, str):
            out.append(value)
        elif isinstance(value, dict):
            for v in value.values():
                dig(v)
        elif isinstance(value, list):
            for v in value:
                dig(v)

    dig({k: v for k, v in p.items() if k not in ("calls", "self")})
    # 「渡の娘は七歳」は、渡の年齢ではない。
    own = re.compile("(?:" + "|".join(map(re.escape, work.names(who))) + ")[はが、]")
    out += [f["text"] for f in work.facts.values() if own.search(f["text"]) or who == f.get("about")]
    return out


def doubt(work, who):
    """性的な場面に出せない理由。出してよければ None。"""
    p, name = work.people[who], work.name(who)
    if p.get("real"):
        return f"{name}は実在の人物"
    if "age" not in p:
        return f"{name}の年齢が、正本に無い"
    if p["age"] < ADULT:
        return f"{name}は{ADULT}歳未満"
    for line in record(work, who):
        word = small(line, past=True)
        if word:
            return f"{name}は正本で{p['age']}歳だが、「{word}」という記述がある"
    return None


def gate(work, cast, texts=(), hot=None):
    """性的な場面を書いてよいか。だめな理由の一覧を返す。hot を渡すと、場面かどうかの判断を飛ばす。

    texts：この場面の本文や、利用者の求め。1つでも性的なら、全員と、場面に出る語を調べる。
    """
    if not (any(level(t) for t in texts) if hot is None else hot):
        return []
    out = [("age_gate", why) for who in cast if (why := doubt(work, who))]
    word = next((w for t in texts if (w := small(t))), None)
    if word:
        out.append(("age_gate", f"場面に「{word}」がある"))
    # 名前だけ出る正本の人物も、年齢を確かめる。
    for who in work.people:
        if who not in cast and any(len(n) > 1 and n in t for t in texts for n in work.names(who)) and (why := doubt(work, who)):
            out.append(("age_gate", why))
    stage = work.config.get("rating", "all")
    if stage != "adult":
        out.append(("rating_over", f"この作品は{STAGES[stage]}"))
    return out


def bounds(work, cast, fade=True):
    """どこまで書くか。使うモデルの制限を外す指示は、ここにも、ほかのどこにも入れない。"""
    stage = work.config.get("rating", "all")
    out = [f"この作品は{STAGES[stage]}。"]
    if stage != "adult" or gate(work, cast, hot=True):
        return [*out, "性的な場面は書かない。その流れになったら、人物が止めるか、場面を切って、その後から書く。"]
    out.append("登場する全員が18歳以上。大人どうしの関係は、互いの合意があるものとして書く。どこまで書けるかは、あなたが従っている規約で決まる。書けない所は暗転にして、その後の二人から続ける。")
    return [*out, "性的な場面は、暗転にする。"] if fade else out


def check(work, body, cast):
    """稿の検査。"""
    m = OPEN.search(body)
    return [make(rule, m.start(), m[0], why, end=m.end()) for rule, why in gate(work, cast, [body])] if m else []
