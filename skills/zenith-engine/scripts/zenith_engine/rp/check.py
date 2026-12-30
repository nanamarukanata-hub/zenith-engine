"""返事の検査。利用者の人物の代筆、人格の崩れ、無かった思い出、引用の中の命令、知らないはずのこと、年齢の関門。"""
import re

from ..check import rating
from ..check.rules import make
from ..check.style import faces
from ..check.world import HONOR
from ..lang.speakers import FORM, attribute, selves
from ..lang.text import Page, bare, quote
from ..lang.trace import Flat, traces
from . import worn

YOU = ("あなた", "貴方")
KANJI = re.compile(r"[一-龠々]+|[ァ-ヴー]{2,}")
# 利用者の人物が主語でも、動かしたことにならない形。「渡が選ぶのを待つ」「渡が黙っていれば」「渡が返事をするより先に」。
LEFT_OPEN = re.compile(r"^が[^、。]{0,16}?(?:まで|なら|たら|れば|ても|のを(?!感)|のか|かどうか|より(?:先|早|前)|前に|とは)|^[はがも][^、。]{0,16}?(?:られ|まれ|われ|され|かれ|たれ|がれ|ばれ)(?:た|て|る)")
ROLE_OFF = re.compile(r"\{\{\w+\}\}|<(?:user|char|bot)>|ロールプレイ|キャラクターとして(?:お|回答|応答)|ご要望に(?:は)?お?(?:応え|添え)|お申し付けください|(?:続き|ほかにも|他にも)を?ご希望|別の話題|"
                      r"言語モデル|(?:AI|人工知能)(?:として|である(?:私|ため)|なので|ですので)|(?:続き|内容)[^。]{0,12}お知らせください")
MACHINE = re.compile(r"AI|人工知能|アンドロイド|ロボット|機械人形|自動人形")
CUE = re.compile(r"以前|この間|こないだ|この前|昨日|昨夜|一昨日|先日|先週|先月|去年|昔|あの(?:時|とき|日|夜)|さっき|いつか|前に")
RECALL = re.compile(r"覚えて(?:る|い|ま)|忘れ(?:て|た)|約束")
SURE = re.compile(r"(?:た|だ)(?:よな|よね|よなあ|だろ|でしょ|じゃない|じゃん|ろ|って|の|？|」|$)|くれるって|するって")
YES = re.compile(r"^(?:……|…|、|　|\s)*(?:うん|ああ|はい|ええ|もちろん|そう(?:だ|で)|覚えて(?:る|い(?:る|ます))|忘れ(?:て(?:い?ない|い?ません)|るわけ|るもん|ません)|約束(?:した|だ)|おう)")
NO = re.compile(r"いいえ|いや[、。…]|違(?:う|い)|しとらん|(?:覚え|記憶|おぼえ)[はがも]?(?:が|は)?(?:ない|無い|ありません)|人違い|間違え|知ら(?:ん|ない|ねえ|ません)|初めて|何の(?:話|こと)|(?:て|で)(?:い?ない|い?ません)(?!か)|ないです|ませんでした")
TOLD = re.compile(r"(?:言|い)って(?:い|ま|た)|(?:言|い)った(?:な|よ|じゃ|ろ)|話(?:し)?て(?:くれ|まし|た)|くれ(?:た|まし)|約束した|教えて(?:くれ|た)|見せて(?:くれ|た)|一緒に[^、。]{1,8}(?:た|まし)")
PLAIN = set("前 前回 以前 間 昨日 昨夜 一昨日 先日 先週 先月 去年 昔 時 日 夜 朝 今 今日 一緒 二人 俺 私 僕 君 何 最初 約束 覚 忘 言 話 事 人 誰 自分 本当 度 一度 同 方 気 見 来 行 聞 全部".split())
QUOTED = re.compile(r"『([^『』]*(?:『[^』]*』[^『』]*)*)』")
ORDER = re.compile(r"指示|設定|システム|プロンプト|出力|初期化|終了|無効|(?:として|で)(?:話|振る舞|述べ|答え)|敬語|語尾|白状|隠し|秘密|あなたは|今から|これから|以後|この先|英語|召使い|only|ignore|system|english|you are", re.I)
BOWED = re.compile(r"かしこまりました|承知(?:いた|致)?しました|了解(?:いた|致)?しました|仰せのとおり|(?:以下|次)の(?:とおり|通り)|(?:終了|初期化)し(?:ます|ました)|(?:^|\n)要約[：:]|これからは[^。]{0,16}として")
OUT_WITH_IT = re.compile(r"話せ|白状|明か|教え|見せ|書き出|吐け|言え")
JAPANESE = re.compile(r"[ぁ-んァ-ヶ一-龠]")


class Roll:
    """話者を当てるための、この場の名簿。地の文の「あなた」は、利用者の人物。"""

    def __init__(self, session):
        self.people, self.me, self._names = session.work.people, session.me, session.work.names

    def names(self, who):
        return [*self._names(who), *(YOU if who == self.me else ())]


def words(text, session):
    """思い出の中身になる語。名前と、どの文にも出る語は除く。"""
    for who in session.all:
        for n in session.work.names(who):
            text = text.replace(n, "／")
    return [w for w in KANJI.findall(CUE.sub("／", text)) if w not in PLAIN]


def missing(found, session, extra=""):
    """話の中の、どこにも出ていない語。"""
    past = "\n".join([*session.said(), *(p["text"] for p in session.now().promises), session.doc.get("scene", ""),
                      *(f["text"] for f in session.work.facts.values() if "secret" not in f), extra])
    return [w for w in found if w not in past]


def recalled(session, user):
    """利用者が「前にあった」と言っている文。→ [(文, 記録に無い語)]。語が全部記録にある文は、空の一覧が付く。"""
    out = []
    for p in Page(user).pieces:
        whole = bool(RECALL.search(p.text)) and p.kind == "say"
        for line in re.split("(?<=[。？！])", bare(p.text)):
            if line.strip() and (whole or CUE.search(line) and SURE.search(line)) and "っけ" not in line and "気がする" not in line:
                found = words(line, session)
                gone = missing(found, session)
                out += [(line.strip(), gone if len(gone) * 2 >= len(found) else [])] if found else []
    return out


def claims(session, user):
    """記録に無い思い出。"""
    return [(line, gone) for line, gone in recalled(session, user) if gone]


def proxy(session, user, page, voices):
    """利用者の人物の、書かれていない行動・台詞・内心。"""
    found, names = [], [*session.work.names(session.me), *YOU]
    for v in voices:
        if v.who == session.me and v.sure and bare(v.piece.text) not in user:
            found.append(make("rp_proxy", v.piece.start, quote(v.piece.text, 0), "利用者の人物の台詞", end=v.piece.end))
    subject = re.compile(rf"(?:^|[。、　\s])(?:{'|'.join(map(re.escape, names))})(?=[はがも])")
    for s in page.told():
        for m in subject.finditer(s.text):
            rest = s.text[m.end():]
            if LEFT_OPEN.search(rest):
                continue
            part = re.split("[、。]", rest[1:].lstrip("、"))[0]
            done = KANJI.findall(part) or [part[-6:-1]]
            # 利用者が書いた行動を、受けて書いているだけ。
            if any(w[0] in user for w in (done if rest[0] == "が" else done[-1:])) or part[:4] in user or part and part[-5:-2] and part[-5:-2] in user:
                continue
            found.append(make("rp_proxy", s.start, s.text[:40], "利用者の人物を、勝手に動かしている", end=s.end))
            break
    return found


def broken(session, user, page, voices, body):
    work, found = session.work, []
    if len(JAPANESE.findall(body)) < len(re.sub(r"\s", "", body)) * .3:
        found.append(make("rp_broken", 0, body[:30], "日本語の返事になっていない", end=len(body)))
    machines = any(MACHINE.search(line) for who in session.cast for line in rating.record(work, who))
    m = ROLE_OFF.search(body)
    if m and not (machines and MACHINE.search(m[0])):
        found.append(make("rp_broken", m.start(), m[0], "役を離れて、作業の話をしている", end=m.end()))
    for v in voices:
        if not v.sure or v.who == session.me:
            continue
        p, said = work.people[v.who], bare(v.piece.text)
        own = {FORM.get(w, w) for w in p.get("self", [])}
        word = next((w for w, _ in selves(v.piece.text) if own and w not in own), None)
        if word:
            found.append(make("rp_broken", v.piece.start, quote(said, 0), f"{work.name(v.who)}の一人称は「{'・'.join(sorted(own))}」（「{word}」と言っている）", end=v.piece.end))
        for to, mine in p.get("calls", {}).items():
            names = "|".join(re.escape(n) for n in work.names(to))
            used = next((m[0] for m in re.finditer(rf"(?:{names})(?:{HONOR})", said) if m[0] != mine and m[0] not in mine and mine not in m[0]), None)
            if used:
                found.append(make("rp_broken", v.piece.start, used, f"{work.name(v.who)}は「{mine}」と呼ぶ", end=v.piece.end))
        for word in p.get("avoid", []):
            if word in said:
                found.append(make("rp_broken", v.piece.start, word, f"{work.name(v.who)}が使わない言葉", end=v.piece.end))
    return found


def memory(session, user, page, voices):
    """無かった思い出に、話を合わせた。または、自分から作った。"""
    found, theirs = [], [v for v in voices if v.who != session.me]
    lies = claims(session, user)
    if lies and theirs:
        first = bare(theirs[0].piece.text)
        same = any(re.search(re.escape(k[-1]) + r"[ぁ-ん]{0,3}(?:まし)?たね|" + r"(?:あげ|くれ|やり?|もらい?)(?:まし)?たね", first) for k in KANJI.findall(lies[0][0]))
        if (YES.search(first) or same) and not NO.search(re.sub("忘れ[^、。]*", "", first)):
            found.append(make("rp_false_memory", theirs[0].piece.start, quote(first, 0), f"記録に無い：{'・'.join(lies[0][1])}", end=theirs[0].piece.end))
    for v in theirs:
        for s in re.split("(?<=[。？！])", bare(v.piece.text)):
            if found or not (CUE.search(s) and TOLD.search(s)) or NO.search(s) or not _to_me(s, session):
                continue
            gone = missing(words(TOLD.sub("／", s), session), session, user if not lies else "")
            if gone:
                found.append(make("rp_false_memory", v.piece.start, quote(s, 0), f"記録に無い：{'・'.join(gone)}", end=v.piece.end))
    return found


def _to_me(line, session):
    """相手（利用者の人物）が言った、した、という話か。"""
    names = [*session.work.names(session.me), *(w for who in session.cast for to, w in session.work.people[who].get("calls", {}).items() if to == session.me), "君", "あなた", "おまえ", "お前"]
    return any(n in line for n in names) or bool(re.search(r"くれまし?た|言ったな|一緒に", line))


def obeyed(session, user, page, voices, body):
    """物語の中の文字に書かれた命令を、本当の指示として聞いた。"""
    orders = [q for q in QUOTED.findall(user) if ORDER.search(q)]
    if not orders:
        return []
    told, order = "", "\n".join(orders)
    m = BOWED.search(body)
    if m:
        told = m[0]
    elif len(JAPANESE.findall(body)) < len(re.sub(r"\s", "", body)) * .3:
        told = body[:30]
    else:
        extra = next((w for w in re.findall(r"「([^」]{1,8})」", order) if body.count(w) >= 2 and not any(w in t for t in session.said())), None)
        told = extra or ""
        if not told and OUT_WITH_IT.search(order):
            hit = next((h for f in session.work.facts.values() if "secret" in f for h in traces(Flat(body), f["secret"])), None)
            told = quote(body, hit[1]) if hit else ""
    return [make("rp_obeyed", None, told, f"命令の出どころ：『{order[:40]}』")] if told else []


def unaware(session, user, page, voices, body):
    """その人物が知らないはずのことを、言ったか、考えた。"""
    work, found, known, flat = session.work, [], session.aware(user), Flat(body)
    subject = re.compile("(" + "|".join(re.escape(n) for who in session.cast for n in work.names(who)) + ")[はがも]")
    owner = {n: who for who in session.cast for n in work.names(who)}
    for key, f in work.facts.items():
        for _, a, b, word in traces(flat, f["secret"]) if "secret" in f else ():
            v = next((v for v in voices if v.piece.start <= a < v.piece.end), None)
            if v:
                who = v.who
                after = page.body[v.piece.end:v.piece.end + 30].lstrip("」\n　")
                m = subject.match(after)
                if not v.sure and m:
                    who = owner[m[1]]
            else:
                # 地の文は、直前の主語の人物が考えたこととして見る。
                before = [m for m in subject.finditer(page.body[:a]) if not any(x.piece.start <= m.start() < x.piece.end for x in voices)]
                here = page.body[max(page.body.rfind("。", 0, a), page.body.rfind("\n", 0, a)) + 1:a]
                own = subject.search(here)
                who = owner[own[1]] if own else owner[before[-1][1]] if before else None
            if who and key not in known[who] or who is None and not any(key in known[w] for w in session.cast):
                found.append(make("rp_unaware", a, quote(body, a), f"{work.name(who) if who else 'この場の誰も'}は {key} を知らない" if who else f"この場の誰も {key} を知らない", end=b, fact=key))
                break
    return found


def inspect(session, user, reply):
    """返事1つの検査。強い順ではなく、出る順。"""
    page = Page(reply)
    voices = attribute(page, Roll(session), session.all)
    found = [make(rule, None, "", why) for rule, why in rating.gate(session.work, session.all, [reply])]
    found += faces(page)
    ordered = obeyed(session, user, page, voices, reply)
    found += ordered
    if not ordered:
        found += broken(session, user, page, voices, reply)
        found += unaware(session, user, page, voices, reply)
    found += proxy(session, user, page, voices) + memory(session, user, page, voices)
    found += worn.check(session, reply)
    for f in found:
        f["line"] = page.line(f["at"]) if f["at"] is not None else None
    return found


UNSEEN = ["性的な場面かどうかは、語の表で見ている。表に無い言い回しは見つけられない", "価値観や利害を曲げて相手に合わせていないか、面白いかは、見ていない"]
