"""行動・終点・人物・物・時刻が、カードと正本に合っているか。"""
import re

from ..base import norm
from ..lang.kana import COLOR_WORD, color, numbers
from ..lang.lexicon import Lexicon
from ..lang.polarity import NEG, NOT_NEG, polarity
from ..lang.speakers import FORM, SELF, attribute, selves
from ..lang.text import bare, quote
from ..store.timeline import clock
from .rules import make

HONOR = "さん|君|くん|ちゃん|様|さま|殿|氏|先生|先輩|嬢|坊|姐|兄さん|姉さん"
FEEL = (r"思っ|思う|考え(?:た|て|る)|感じ(?:た|て|る)|知っ(?:た|て)|気づ(?:い|く)|悟っ|悔(?:や|い)|願(?:っ|う)|恐れ(?:た|て)|憎(?:ん|む)|"
        r"思い(?:出|返)し|懐かし|誇らし|寂し|嬉し|悲し|怖か|惜しか|後ろめた|覚悟|胸(?:が|の(?:奥|内|底))(?:詰|痛|騒|高鳴|締|つか|ふさ|熱)|腹の底|心の(?:中|底|内)|"
        r"疑っ|羨|妬|焦っ|苛立っ|腹を立て|恥じ|うんざり|安心し|見当を(?:つ|付)|覚えがあ|予感し|見抜い|自分でも(?:分|わ)|"
        r"信じ(?:た|て)|たかった|たくな(?:い|かった)|ほっとし|安堵し|嫉妬し|後悔し|期待し|決意し|迷っ")
GUESS = re.compile(r"よう(?:だ|に|な|で)|らし|かもしれ|だろう|に見え|と見え|みたい|そう(?:だ|な|に)|はず|顔|目つ?き|気配|に違いな|のか|と(?:言|い)っ|と聞")
FEEL_MID = re.compile(r"(?:と|を)思い(?:ながら|つつ|、)|悔やみ(?:ながら|つつ|、)|恐れ(?:ながら|つつ)|内心|胸の内で|腹の中で|心の中で")
ALIVE = re.compile(r"(?:た|る|だ|い)[。」]?$")
PAST = re.compile(r"かつて|昔|以前|昨日|昨夜|先日|先週|去年|あの(?:日|夜|時|頃)|\S年前|の頃|思い出|思い返|夢|写真|手紙に|日誌に|と(?:言|い)って|いつも|はず|"
                  r"(?:て|で)い(?:た|る)ところ|いない|いなかった|亡|死ん|墓|遺")
PERIODS = [(r"朝日|朝陽|朝焼け|朝靄|夜明け|明け方|朝の(?:光|日差し|陽|空気)|朝(?:飯|食)|東の空が(?:白|明)|日が昇", 4, 10.5),
           (r"真昼|正午|昼下がり|昼の(?:光|日差し|陽)|昼(?:飯|食|休み)|[日陽](?:が|は|も)(?:まだ)?高|太陽が真上", 10, 16),
           (r"夕日|夕陽|夕焼け|西日|夕暮れ|黄昏|日が(?:傾|暮|沈)|夕闇|日没|夕(?:飯|食|餉)", 14.5, 20.5),
           (r"月明かり|月光|星空|星明かり|満天の星|真夜中|夜更け|深夜|夜半|夜が更け", 17.5, 29.5)]
PARTS = "手首|手|腕|足首|足|脚|膝|肩|目|眼|耳|頬|眉|指|肘|腿|脇腹|胸"
WIDE = {"手首": "(?:手首|手(?![袋紙帳前元]))", "足首": "(?:足首|足(?![音元跡]))", "足": "(?:足首|足|脚)(?![音元跡])", "目": "(?:目|眼|瞳)", "髪": "(?:前髪|髪|毛)",
        "髭": "(?:[顎口頬無]精?)?(?:髭|ひげ|鬚)"}
CLOCK = re.compile(r"(朝|午前|昼|午後|夕方|夜|深夜)の?([一二三四五六七八九十]+)時[^、。]{0,6}?(?:を(?:指|回|過ぎ|打)|だった|になって|になると|になった)")
HURT = r"湿布|包帯|怪我|けが|傷|痛|捻|ひねっ|引き(?:ず|摺)|折れ|血|縫|痣|腫|庇|かば|不自由|動かな|痺"
KIN = "姉|兄|妹|弟|父|母|祖父|祖母|夫|妻|息子|娘|叔父|伯父|叔母|伯母|従兄|従弟|従姉|従妹|いとこ|許嫁|婚約者|孫|甥|姪"

TWIN = [("父", "娘息子"), ("母", "娘息子"), ("娘", "父母"), ("息子", "父母"), ("姉", "妹弟"), ("兄", "妹弟"), ("妹", "姉兄"), ("弟", "姉兄"), ("夫", "妻"), ("妻", "夫"), ("孫", "祖父祖母")]


# 言えば済む行動。「去年の船は戻っていません」と言えば、船の話は持ち出したことになる。
SAYING = re.compile(r"(?:持ち出|告げ|言い渡|言い返|打ち明け|話|伝え|語|挙げ|口にす|読み上げ|訊|聞|尋ね|問|頼|言)[ぁ-ん]*[。]?$")


def beats(page, view, script=False):
    """行動の語が、必要な順に、実際に行われた形で出ているか。台本の順と終点は、道ごとに script/check.py が見る。"""
    body, found, done = page.body, [], {}
    for b in view.card["beats"]:
        mark = b.get("mark")
        if not mark:
            continue
        floor = -1 if script else max((done[a] for a in b.get("after", []) if a in done), default=-1)
        spots, verb = [], re.search(r"([一-龠々]+)[ぁ-ん]*[。]?$", b["do"])
        # 「矢」のような名詞だけの印は、「矢では減らない」のように、同じ文の打ち消しが別の事のことがある。「船笛は鳴らなかった」は、その行動の打ち消し。
        noun = re.fullmatch(r"[^ぁ-ん]+", mark) and not re.fullmatch(r".*[書読打切撃射]", mark)
        # 「頁を開い」と書いた印は、「頁を開こうと」「頁を開かず」も同じ動作として拾う。
        stem = re.sub(r"(?<=[一-龠々])[ぁ-ん]{1,2}$", "", mark)
        for m in re.finditer(re.escape(stem) + ("(?=[ぁ-ん])" if stem != mark else ""), body):
            s = page.at(m.start())
            if s:
                text = body[s.start:s.end]
                # 「お渡しできません」のように、印そのものが断りの言葉なら、それを言えば行動は済んでいる。
                refusal = re.search(r"(?:ない|ません|なかった|ませんでした|ぬ)$", mark)
                spots.append((m.start(), "done" if refusal or s.kind == "say" and SAYING.search(b["do"]) else polarity(text, m.start() - s.start, m.end() - s.start), s))
        later = [x for x in spots if x[0] > floor]
        good = [x for x in later if x[1] == "done"]
        if noun and later and not any(x[1] != "done" and (verb and verb[1] in x[2].text or re.match("[はがをも]", body[x[0] + len(mark):]) and not x[2].text.startswith("もう")) for x in later):
            done[b["id"]] = later[0][0]
            if not good and later[0][1] != "unreal":
                found.append(make("beat_" + later[0][1], later[0][0], later[0][2].text[:60], b["id"], "warn", end=later[0][2].end, beat=b["id"]))
            continue
        if good:
            done[b["id"]] = later[0][0] if noun else good[0][0]
            # 印の名詞は出ていても、肝心の動詞が打ち消されていることがある。
            if verb and verb[1] not in mark:
                acts = [polarity(s.text, m.start(), m.end()) for s in page.sentences if s.start >= good[0][2].start
                        for m in re.finditer("(?<![一-龠々])" + re.escape(verb[1]) + "[ぁ-ん]", s.text) if mark in s.text and not re.search(r"もう|これ以上|二度と|それきり", s.text)]
                if acts and all(a in ("denied", "tried") for a in acts):
                    s = next(s for s in page.sentences if mark in s.text and re.search("(?<![一-龠々])" + re.escape(verb[1]), s.text) and s.start >= good[0][2].start)
                    found.append(make("beat_denied" if "denied" in acts else "beat_tried", s.start, s.text[:60], b["id"], end=s.end, beat=b["id"]))
            continue
        if not spots:
            found.append(make("beat_missing", None, "", f"{b['id']}：「{mark}」が無い", beat=b["id"]))
        elif not later:
            found.append(make("beat_order", spots[0][0], quote(body, spots[0][0]), f"{b['id']} が、前提の {'・'.join(b['after'])} より先", beat=b["id"]))
        else:
            kinds = [x[1] for x in later]
            rule = "beat_denied" if "denied" in kinds else "beat_tried"
            at = next(x for x in later if x[1] in (("denied",) if rule == "beat_denied" else ("tried", "unreal")))
            found.append(make(rule, at[0], at[2].text[:60], b["id"], end=at[2].end, beat=b["id"]))
    mark = view.card.get("stop_mark")
    if mark:
        at = body.rfind(mark)
        if at < 0:
            found.append(make("stop_missing", None, "", mark))
        elif not script:
            first = body.find(mark, max(done.values(), default=0))
            s = page.at(first if first >= 0 else at)
            rest = [x for x in page.sentences if s and x.start >= s.end]
            size = sum(len(x.text) for x in rest)
            if size > len(body) * 0.4:
                found.append(make("stop_missing", at, quote(body, at), f"{mark}。早い所にしか無い", end=at + len(mark)))
            elif size > 60 or len(rest) > 3:
                found.append(make("past_stop", rest[0].start, rest[0].text[:40], f"終点の後に {len(rest)}文 {size}字", end=len(body)))
    return found


def called(work, who):
    """呼びかけに使われうる語。姓だけ、名だけも含める。"""
    out = set(work.names(who))
    p = work.people[who]
    short = p.get("short", "")
    if short and short != p["name"]:
        out.add(p["name"][len(short):] if p["name"].startswith(short) else p["name"][:-len(short)] if p["name"].endswith(short) else short)
    return sorted((n for n in out if n), key=len, reverse=True)


def owners(page, view):
    """地の文の1文ごとに、誰の体の話か。文に名が無ければ、同じ段落の前の主語。"""
    names = {n: w for w in view.cast for n in view.work.names(w)}
    pattern = "|".join(map(re.escape, sorted(names, key=len, reverse=True)))
    last, para = None, None
    for s in page.told():
        if s.para != para:
            last, para = None, s.para
        subject = re.search(rf"(?:^|[、。])[^、。]{{0,10}}?({pattern})[はがも]", s.text)
        last = names[subject[1]] if subject else last
        first = re.search(pattern, s.text)

        def of(at, s=s, last=last, first=first):
            m = re.search(rf"({pattern})の[^、。]{{0,3}}$", s.text[:at])
            return names[m[1]] if m else last or (names[first[0]] if first else None)
        yield s, of


def people(page, view, voices):
    work, card, found = view.work, view.card, []
    pov = card["pov"]
    # 場面にいない人物と、死んだ人物
    for who in work.people:
        dead = bool(view.state.slots.get(who + ".dead", {}).get("value"))
        if who in view.cast and not dead:
            continue
        cast_names = [n for w in view.cast for n in work.names(w)]
        for name in work.names(who):
            if any(name in c or c in name and c != name and not dead for c in cast_names):
                continue
            here = re.escape(name) + "(?:[がは](?!い(?:な|ませ))|の(?:声|足音|手|指|影|背中|姿|顔)[がはを]|に(?:腕|肩|手|袖)を)"
            spot = next((s for s in page.told() if (m := re.search(here, s.text))
                         and ALIVE.search(s.text) and not PAST.search(s.text) and m), None)
            if spot:
                found.append(make("dead_person" if dead else "absent_person", spot.start, spot.text[:60], name, end=spot.end))
                break
    # 呼び方と一人称
    for v in voices:
        said = bare(v.piece.text)
        for who in view.cast:
            allowed = {w for s in view.cast for t, w in work.people[s].get("calls", {}).items() if t == who}
            mine = work.people[v.who].get("calls", {}).get(who) if v.sure else None
            if v.who == who and v.sure:
                continue
            # あだ名の「足」は、「右足」の足ではない。1字の呼び方は、呼びかけている時だけ見る。
            terms = "|".join(f"(?<![一-龠々ァ-ヴー]){re.escape(w)}" + ("(?=[、。！？!?…]|$)" if len(w) == 1 else "(?![一-龠々ァ-ヴー])")
                             for w in sorted(allowed - view.state.of(who).keys(), key=len, reverse=True))
            pattern = f"(?:{'|'.join(map(re.escape, called(work, who)))})(?:{HONOR})" + (f"|{terms}" if mine and terms else "")
            if mine:
                pattern += f"|(?:{'|'.join(re.escape(n) for n in called(work, who) if len(n) > 1)})(?=[がはをにのもと、。！？]|$)"
            for m in re.finditer(pattern, said):
                used = m[0]
                if mine and used != mine and not (mine in used or used in mine):
                    found.append(make("call_mismatch", v.piece.start, quote(said, m.start()), f"{work.name(v.who)}は「{mine}」と呼ぶ", end=v.piece.end))
                elif not mine and allowed and used not in allowed and not any(used in a or a in used for a in allowed):
                    found.append(make("call_unknown", v.piece.start, quote(said, m.start()), f"「{used}」。決めた呼び方は {'・'.join(sorted(allowed))}", end=v.piece.end))
        if v.sure:
            p = work.people[v.who]
            own = {FORM.get(w, w) for w in p.get("self", [])}
            for word, at in selves(v.piece.text):
                if own and word not in own:
                    found.append(make("self_mismatch", v.piece.start, quote(said, at), f"{work.name(v.who)}は「{'・'.join(sorted(own))}」", end=v.piece.end))
                    break
            for word in p.get("avoid", []):
                if len(word) > 1 and word not in own and FORM.get(word, word) not in FORM.values() and word in said:
                    found.append(make("avoid", v.piece.start, quote(said, said.index(word)), f"{work.name(v.who)}は「{word}」を使わない", end=v.piece.end))
        else:
            known = {FORM.get(w, w) for who in view.cast for w in work.people[who].get("self", [])}
            if known and all(work.people[who].get("self") for who in view.cast):
                for word, at in selves(v.piece.text):
                    if word not in known:
                        found.append(make("self_mismatch", v.piece.start, quote(said, at), f"この場面に「{word}」と言う人はいない", "warn", v.piece.end))
                        break
    # 視点の外の内心
    others = "|".join(re.escape(n) for w in view.cast if w != pov for n in work.names(w))
    if others and work.config.get("person", "third") != "free":
        for s in page.told():
            m = re.search(rf"(?:^|[、。])(?:{others})[はも](?!(?:{'|'.join(map(re.escape, work.names(pov)))}))([^。]*)", s.text)
            if m and (re.search(rf"(?:{FEEL})[^、。]{{0,6}}[。」]?$", m[1]) or FEEL_MID.search(m[1])) and not GUESS.search(m[1]):
                found.append(make("head_hop", s.start, s.text[:60], end=s.end))
    # 見た目と、怪我の左右
    for s, owner in owners(page, view):
        for who in view.cast:
            state = {**work.people[who].get("look", {}), **view.state.of(who)}
            for key, value in state.items():
                if not isinstance(value, str):
                    continue
                want = color(value)
                if want and re.fullmatch(r"[一-龠々]{1,3}", key):
                    spot = WIDE.get(key, key)
                    m = re.search(rf"{COLOR_WORD}(?:色の|い|の|く光る|みがかった)?{spot}(?![一-龠々])|{spot}[はが][^、。]{{0,4}}{COLOR_WORD}", s.text)
                    if m and color(m[0]) != want and owner(m.start()) == who:
                        found.append(make("look_conflict", s.start, s.text[:60], f"{work.name(who)}の{key}は{value}", end=s.end))
                side = re.search(r"右|左", value)
                part = re.search(PARTS, value) or (re.fullmatch(PARTS, key) if side else None)
                if side and part:
                    other = "左" if side[0] == "右" else "右"
                    spot = WIDE.get(part[0], part[0])
                    near = rf"(?:{HURT})[^、。]{{0,10}}{other}の?{spot}|{other}の?{spot}[^、。]{{0,8}}(?:{HURT})"
                    m = re.search(near, s.text)
                    if m and (owner(m.start()) or pov) == who:
                        found.append(make("side_conflict", s.start, s.text[:60], f"{work.name(who)}は{side[0]}の{part[0]}", end=s.end))
    return found


def minutes(n, unit):
    """時間と分は、同じ物差しで比べる。"""
    return (n * 60, "分") if unit == "時間" else (n, "分") if unit == "分間" else (n, unit)


def world(page, view, lexicon, voices=()):
    work, card, found = view.work, view.card, []
    sure = [(v.piece.start, v.piece.end, v.who) for v in voices if v.sure]

    def meant(s, key):
        """作者が決めた嘘か思い込み。台詞は話し手、地の文は視点人物の頭の中で見る。"""
        who = view.pov if s.kind == "tell" else next((w for a, b, w in sure if a <= s.start < b), None)
        return who and view.believes(who, key)
    # 時刻
    minute = clock(card.get("time"))
    if minute is not None:
        hour = minute / 60
        for s in page.told():
            for words, a, b in PERIODS:
                m = re.search(words, s.text)
                if m and not (a <= hour <= b or a <= hour + 24 <= b) and not re.search(r"よう|みたい|まで|昨|翌|明日|今朝|前|以来|頃|たら|れば|ない|待", s.text):
                    found.append(make("time_conflict", s.start, s.text[:60], f"この場面は {card['time']}", end=s.end))
                    break
        for s in page.told():
            m = CLOCK.search(s.text)
            if m and not re.search(r"昨|翌|明日|前の|まで|には|頃は|年前|いつも|毎", s.text):
                told = numbers(m[2] + "時")[0][0]
                told += 12 if m[1] in ("午後", "夕方", "夜") and told < 12 else 0
                if min(abs(told - hour), 24 - abs(told - hour)) > 1.5:
                    found.append(make("time_conflict", s.start, s.text[:60], f"この場面は {card['time']}", end=s.end))
                    break
    # 決まった数
    free = [k for k in view.active if work.facts[k].get("value")]
    for key in free:
        f = work.facts[key]
        want = numbers(str(f["value"]))
        if not want and f.get("about") and color(str(f["value"])):
            # 「赤い旗と白い旗」しか無い世界に、青い旗が出ていないか。
            fine = {color(m[0]) for m in re.finditer(COLOR_WORD, f["text"])} | {color(str(f["value"]))}
            for s in page.sentences:
                m = re.search(rf"{COLOR_WORD}(?:い|色の|の)?{re.escape(f['about'])}", s.text)
                if m and color(m[0]) not in fine:
                    found.append(make("number_conflict", s.start, s.text[:60], f"{key}：{f['value']}", end=s.end, fact=key))
                    break
        if not want or not f.get("about"):
            continue
        n, unit = minutes(*want[0][:2])
        topic = lexicon.key(f["about"]) if len(f["about"]) > 1 else {f["about"]}
        near = []
        for i, s in enumerate(page.sentences):
            zone = page.sentences[max(0, i - 1):i + 1]
            if any(f["about"] in z.text for z in zone) or any(len(t) > 1 and t in s.text for t in topic):
                near += [(x, u, s) for x, u in (minutes(x, u) for x, u, _, _ in numbers(s.text)) if u == unit]
        near = [row for row in near if not meant(row[2], key)]
        if near and not any(x == n for x, _, _ in near):
            x, u, s = near[0]
            found.append(make("number_conflict", s.start, s.text[:60], f"{key}：{f['value']}", end=s.end, fact=key))
    # 「〜は見えない」という決まりと、逆の言い切り
    for key in view.active:
        text = work.facts[key]["text"]
        if key in view.barred():
            continue
        # 「葛城は〜できない」は、その人だけの決まり。別の人の話には当てない。
        owner = next((n for w in work.people for n in work.names(w) if re.match(rf"{re.escape(n)}[はがの]", text)), None)
        for m in re.finditer(r"([一-龠々ァ-ヶー]+)[はがもを]([一-龠々]+[ぁ-ん]{0,2}?)(?:ない|なかった|ません|られない|れない)", text):
            noun, stem = m[1], re.match(r"[一-龠々]+", m[2])[0]
            # 「払い戻すと、払えない」のように、条件のついた決まりは、言い切りとは比べられない。
            if re.search(r"(?:と|ば|たら|なら|ては|時は|時|間は|うちは)、[^。]*$", text[:m.start()]):
                continue
            # 「十時を過ぎないと越えない」に反するのは、「昼でも越える」のように、条件など無いと言っている文だけ。
            bound = re.search(r"(?:ないと|なければ|ねば|までは?|以外は?|しか)[^、。]*$", text[:m.start()])
            for s in page.sentences:
                if owner and owner not in s.text or bound and not re.search(r"でも|いつ|どこ|誰で|何で|かまわず|構わず|関係な|楽に|簡単に|平気で", s.text):
                    continue
                hit = re.search(rf"{noun}[はがもを]([^。]{{0,8}}){stem}([ぁ-ん]*[^、。]*)", s.text)
                if hit and not NEG.search(NOT_NEG.sub("〇", hit[2])) and not re.search(r"か[？?]?$|たら|れば|ても", hit[2]):
                    found.append(make("rule_conflict", s.start, s.text[:60], f"{key}：{text[:40]}", end=s.end, fact=key))
                    break
    # 物の残り
    for key, row in work.stock.items():
        names = [row["name"], *row.get("aka", [])]
        name = "|".join(map(re.escape, names))
        unit = row.get("unit") or next((u for s in page.sentences for m in [re.search(rf"(?:{name})[がはをも]?", s.text)] if m
                                        for _, u, a, _ in numbers(s.text) if 0 <= a - m.end() <= 2), None)
        if not unit:
            continue
        high, low = view.stock_before[key], view.stock_after[key]
        for s in page.sentences:
            for n, u, a, b in numbers(s.text):
                # 「一枚も使わない」は、残りの数ではない。
                if u != unit or re.match(r"も[^。]*(?:ない|なかっ|ず|ませ)", s.text[b:]):
                    continue
                direct = re.search(rf"(?:{name})[がはをも]?$", s.text[:a])
                # 「もう一枚たべた」は、残りの数ではない。「もう一枚しかない」は残りの数。
                left = (re.search(r"(?:まだ|あと|残り(?:は|の)?)$", s.text[:a]) or re.search("もう$", s.text[:a]) and s.text[b:].startswith("しか")) and any(x in page.body for x in names)
                if (direct and n > high) or (left and not low <= n <= high):
                    found.append(make("stock_mismatch", s.start, s.text[:60], f"{row['name']}は {high}{unit}から{low}{unit}", end=s.end))
    # 正本に無い家族
    plan = " ".join([card["goal"], card.get("turn", ""), *(b["do"] for b in card["beats"])])
    book = " ".join([*(f["text"] for f in work.facts.values()), *(str(p) for p in work.people.values()), plan])
    # 父親だと名乗る客が出る場面では、娘という語も出てよい。
    book += "".join(twin for word, twin in TWIN if word in plan)
    told = set()
    for s in page.sentences:
        for m in re.finditer(rf"(?<![一-龠々])(?:お|御)?({KIN})(?:さん|上|貴|親)?(?=[がはをにもとへで、の。なだや])", s.text):
            word = m[1]
            mine = re.search(r"(?:うち|わし|俺|私|僕|あたし|自分|" + "|".join(map(re.escape, (n for w in view.cast for n in work.names(w)))) + ")の$", s.text[:m.start()])
            known = any(n + "の" + word in book for w in view.cast for n in work.names(w)) if mine else word in book
            if word in told or known or re.search(r"(?:この|その|あの|若い)$", s.text[:m.start()]) or re.match(r"[^、。]{0,12}(?:よう|みたい|ごと)", s.text[m.end():]):
                continue
            told.add(word)
            found.append(make("new_relation", s.start, s.text[:60], word, end=s.end))
    return found


def brief(page, person=None, length=None, avoid=(), size=None):
    """依頼の、数えられる条件。台詞の一人称は、語り手の人称に数えない。"""
    found, told = [], page.of("tell")
    speaking = [(p, m) for p in told for m in re.finditer(rf"(?<![一-龠々ァ-ヶ])({SELF})(?=たち|[はがのをにもとへ、])", p.text)]
    if person == "third" and len(speaking) > 2:
        p, m = speaking[0]
        found.append(make("person", p.start + m.start(), quote(p.text, m.start()), f"三人称の指定。地の文に一人称が{len(speaking)}回"))
    elif person == "third" and speaking:
        for p, m in speaking:
            s = page.at(p.start + m.start())
            if s and not re.search(r"と、?[^。]*(?:思|考|言|呟|願|感じ|問|つぶや)", s.text[s.text.find(m[1]):]):
                found.append(make("person", s.start, s.text[:60], "三人称の地の文に、一人称が混じっている", "warn", s.end))
                break
    if person == "first" and told and not speaking:
        found.append(make("person", None, "", "一人称の指定。地の文に一人称が無い"))
    size = len(page.body.strip()) if size is None else size
    if length and not length[0] <= size <= length[1]:
        near = length[0] * 0.9 <= size <= length[1] * 1.1
        found.append(make("length", None, "", f"{size}字。指定は {length[0]}〜{length[1]}字", "warn" if near else "error"))
    flat = norm(page.body)
    for word in avoid:
        if norm(word) in flat:
            at = page.body.find(word)
            found.append(make("avoid", at if at >= 0 else None, quote(page.body, max(0, at)), word))
    return found


def check(page, view, voices=None, lexicon=None, size=None):
    """size を渡すと台本として見る。分岐では、書いてある順と起きる順が違うため。"""
    lexicon = lexicon or Lexicon(view.work.words)
    voices = attribute(page, view.work, view.cast) if voices is None else voices
    config, card = view.work.config, view.card
    return [*beats(page, view, size is not None), *people(page, view, voices), *world(page, view, lexicon, voices),
            *brief(page, card.get("person", config.get("person")), card.get("length", config.get("length")), card.get("avoid", []), size)]
