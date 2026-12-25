"""台詞の話者を推定する。確かな時だけ sure にし、検査は sure の行にだけ使う。"""
from dataclasses import dataclass
import re

from .text import bare

SAY = r"(?:言|い)(?:っ|い|う|わ|え)|訊|尋|聞(?:い|き|く|こ)|答|応|返(?:し|す|っ)|呟|つぶや|叫|囁|ささや|怒鳴|笑(?:っ|い|う)|唸|うめ|続け|告げ|促|頼(?:ん|み|む)|命じ|吐き|漏ら|切り出|遮|付け足|念を押|口を開|声を"
HONOR = "さん|さま|様|くん|君|ちゃん|殿|氏|先生|先輩|嬢|坊|っち"
SELF = "わたくし|あたし|わたし|私|僕|ぼく|俺|おれ|わし|儂|吾輩|拙者|あたい|オレ|ボク|ワシ"
SELF_WORD = re.compile(rf"(?<![一-龠々ァ-ヶ])({SELF})(?=たち|達|ら(?:[はがのをにも、]|$)|[はがのをにもとへでって、。…―！？!?だじゃ]|なら|なんか|自身|$)")
FORM = {"わたし": "私", "ぼく": "僕", "おれ": "俺", "オレ": "俺", "ボク": "僕", "ワシ": "わし", "儂": "わし"}


@dataclass
class Voice:
    piece: object
    who: str = None
    sure: bool = False
    why: str = ""


def selves(text):
    """台詞で使われた一人称。入れ子の引用は除く。"""
    return [(FORM.get(m[1], m[1]), m.start()) for m in SELF_WORD.finditer(bare(text))]


def attribute(page, work, cast):
    names = {who: work.names(who) for who in cast}
    owner = {n: who for who in cast for n in names[who]}
    name = "(" + "|".join(sorted(map(re.escape, owner), key=len, reverse=True)) + ")"
    after = re.compile(rf"^(?:と|、と|って)?[、\s]*{name}[はがも][^。]{{0,24}}?(?:{SAY})")
    inline = re.compile(rf"{name}[はがも](?:(?!{name})[^。「」])*、?$")
    subject = re.compile(rf"(?:^|[。、])\s*(?:[^。、「」]{{0,8}}、)?{name}[はがも]")
    calls = {}
    for who in cast:
        for to, word in work.people[who].get("calls", {}).items():
            calls.setdefault(word, (set(), any(n in word for n in names.get(to, ())) or bool(re.search(f"(?:{HONOR})$|[ァ-ヴー]{{2}}", word))))[0].add(who)
    spoken = [i for i, p in enumerate(page.pieces) if p.kind == "say"]
    out = {i: Voice(page.pieces[i]) for i in spoken}

    def settle(i, who, sure, why):
        v = out[i]
        if v.who is None or (sure and not v.sure):
            v.who, v.sure, v.why = who, sure, why

    for i in spoken:
        p = page.pieces[i]
        nxt = page.pieces[i + 1] if i + 1 < len(page.pieces) else None
        prev = page.pieces[i - 1] if i else None
        if nxt and nxt.kind == "tell" and nxt.para == p.para:
            m = after.search(nxt.text)
            if m:
                settle(i, owner[m[1]], True, "直後の地の文")
        if prev and prev.kind == "tell" and prev.para == p.para:
            m = inline.search(prev.text.rsplit("。", 1)[-1])
            if m:
                settle(i, owner[m[1]], True, "直前の地の文")
        # 「船大工の恥だ」「おれは船大工だ」は、呼びかけではない。名も敬称も入らない呼び方は、その形の時は数えない。
        users = {frozenset(who) for word, (who, named) in calls.items() if (word in p.text if named else re.search(rf"{re.escape(word)}(?![のだでな])", p.text))}
        solo = {next(iter(u)) for u in users if len(u) == 1}
        if len(solo) == 1:
            settle(i, solo.pop(), True, "呼び方")
        if nxt and nxt.kind == "tell" and nxt.para == p.para + 1:
            # 「傘、忘れてるよ」／ハルが声をかけた。——次の行の地の文。すぐ後にも台詞があれば、どちらの話者かは決めない。
            m, then = after.search(nxt.text), page.pieces[i + 2] if i + 2 < len(page.pieces) else None
            if m:
                settle(i, owner[m[1]], not (then and then.kind == "say" and then.para <= nxt.para + 1), "次の行の地の文")
        if prev and prev.kind == "tell" and prev.para == p.para - 1 and out[i].who is None:
            found = [owner[m[1]] for m in subject.finditer(prev.text)]
            if found:
                settle(i, found[-1], False, "直前の動作")
    for i in spoken:
        # 「まだだ」と久世が言った。「煙も出ん」——同じ段落で続く台詞は、同じ人。
        same = [out[j] for j in spoken if j < i and page.pieces[j].para == page.pieces[i].para and out[j].sure]
        if same:
            settle(i, same[-1].who, True, "同じ段落の続き")
    if len(cast) == 2:
        # 地の文を挟まずに続く台詞は、二人なら交互に話している。
        for order in (spoken, spoken[::-1]):
            step = 1 if order is spoken else -1
            for i in order:
                j = i + step
                if j in out and out[i].sure and abs(page.pieces[j].para - page.pieces[i].para) == 1:
                    other = next(w for w in cast if w != out[i].who)
                    settle(j, other, True, "交互の会話")
    return [out[i] for i in spoken]
