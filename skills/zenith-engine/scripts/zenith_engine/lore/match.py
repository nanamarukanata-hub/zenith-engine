"""書いた稿を、原作資料と突き合わせる。結果は (規則, 開始, 終了, 引用, 説明, 行のID) の組で返す。"""
from collections import defaultdict
import re

from ..lang.lexicon import Lexicon
from ..lang.speakers import attribute
from ..lang.text import Page, bare
from ..voice.gather import Cast
from .book import FIRM, HONOR, SOLID
from . import mention as m

USE = re.compile(r"で|を(?:使|つか|放|かけ|掛|仕掛|唱|試|見せ|発動|始|打|撃|解|決|繰り出|振|出|張|重|した|する|し)|が(?:発動|決ま|効)|の(?:手応え|体勢|構え)|に入")
SHOUT = re.compile(r"怒鳴|叫|喚|吼|声を(?:荒|張り上げ)|怒声|絶叫")
SORRY = re.compile(r"すまな|すまん|済まな|すみませ|すいませ|ごめん|申し訳|申しわけ|悪かった|許して|お詫び|謝る")
POLITE = re.compile(r"(?:です|ます|ました|ません|でした|ください|ございます|でしょう)(?:[よねかわが]*)[。！？!?、…]*$")
PLAIN = dict(zip("わかがさたなばまら", "うくぐすつぬぶむる", strict=True))
MASU = dict(zip("いきぎしちにびみり", "うくぐすつぬぶむる", strict=True))
HAIL = r"(?:^|[、。！？!?…―　\s]|おい|なあ|ねえ|よう|おう|やあ|さあ|ほら|こら)"


def positive(text):
    """「海に入らない」→「海に入る」。禁じ手を、やってしまった時の形に直す。打ち消しで終わっていなければ None。"""
    text = re.sub(r"[。\s]+$", "", text)
    ban = re.fullmatch(r"(.+?)(?:(?:の|こと)?(?:は|を|も)?、?(?:絶対に?|決して)?(?:しない|禁止|厳禁|禁物|だめ|ダメ|NG)|ことは(?:決して|絶対に?)?(?:ない|できない)|(?<=[てで])は(?:いけない|ならない|だめ|ダメ))", text)
    if ban:
        body = ban[1]
        return body if re.search(r"[うくぐすつぬぶむるてで]$", body) else body + "する"
    hit = re.search(r"(.)(ない|ません|ぬ|まい)$", text)
    if not hit:
        return None
    head, last, how = text[:hit.start(1)], hit[1], hit[2]
    if last == "し" and (how != "ません" or re.search("[一-龠々]{2}$|を$", head)) or last == "せ" and how == "ぬ":
        return re.sub(r"を$", "", head) + "する"
    if how == "まい" and last in PLAIN.values():
        return head + last
    return head + (MASU if how == "ません" else PLAIN).get(last, last + "る")


def alone(lore, body, cast, pov=None, lexicon=None):
    """作品フォルダを使わずに、本文だけを突き合わせる。話者は、名前と呼び方から当てる。"""
    page, who = Page(body), [lore.person(w) for w in dict.fromkeys(cast)]
    crew = Cast({w: lore.names[w] for w in dict.fromkeys([*who, *([lore.person(pov)] if pov else [])])})
    for r in lore.get("call"):
        if r.who in crew.people:
            crew.people[r.who]["calls"][r.to] = r.say
    return page, Match(lore, page, attribute(page, crew, who), who, lore.person(pov) if pov else None, lexicon).run()


def report(lore, body, who=(), pov=None):
    """本文だけを突き合わせた結果を、読める形で返す。who を省くと、本文から拾う。"""
    from ..check.rules import make
    cast = list(who) or list(dict.fromkeys(lore.name(w) for w, *_ in lore.named(body)))
    page, found = alone(lore, body, cast, pov)
    return [dict(line=page.line(at), rule=rule, what=make(rule)["title"], quote=quote, detail=detail, fix=make(rule)["fix"]) for rule, at, _, quote, detail, _ in found]


class Match:
    def __init__(self, lore, page, voices, cast, pov=None, lexicon=None):
        self.lore, self.page, self.cast, self.pov = lore, page, list(cast), pov
        self.lexicon = lexicon or Lexicon()
        self.voices = voices
        calls = defaultdict(dict)
        for r in lore.get("call"):
            calls[r.who][r.say] = r.to
        self.lines = m.read(page, lore, self.lexicon, voices, calls, pov)
        self.where = m.Where(self.lines)
        self.seen, self.out = set(), []

    def add(self, rule, line, a, b, detail, row):
        """同じ行への同じ指摘は、最初の1か所だけ出す。"""
        if (rule, row.id) not in self.seen:
            self.seen.add((rule, row.id))
            self.out.append((rule, line.piece.start + a, line.piece.start + b, line.text[:60], detail, row.id))

    def words(self, row, line):
        """目印の語が、そのまま出ているか。片仮名は、長い語の一部には当てない。"""
        for w in row.words:
            for hit in re.finditer(re.escape(w), line.text):
                if re.fullmatch("[ァ-ヴー]+", w) and (re.search("[ァ-ヴー]$", line.text[:hit.start()]) or re.match("[ァ-ヴー]", line.text[hit.end():])):
                    continue
                return hit.start(), hit.end(), m.stance(line, hit.start(), hit.end())
        return None

    def said(self, row, line):
        """この文が、その行のことを言っているか。(開始, 終了, 言われ方)。"""
        if row.words:
            return self.words(row, line)
        found = m.mention(self.lore.units(row, self.lexicon), line, self.lore)
        if found and m.negative(row.text):
            # 「目が見えない」という行なら、稿の「見えた」は逆のこと、「見えない」がそのこと。
            return *found[1:3], {"said": "denied", "denied": "said"}.get(found[3], found[3])
        return found and found[1:]

    # --- 呼び方 ----------------------------------------------------------------
    def calls(self):
        lore, table = self.lore, defaultdict(lambda: defaultdict(list))
        for r in lore.get("call", None):
            table[r.who, r.to][lore.phase(r)].append(r)
        targets, fixed = {to for _, to in table}, {}
        for (_, to), by in table.items():
            for r in (r for rows in by.values() for r in rows):
                fixed.setdefault(r.say, set()).add(to)
        # 「料理番」「小僧」のような普通の言葉の呼び方は、呼びかけている時だけ数える。「わたしは料理番です」は、呼び方ではない。
        plain = {w for w, whom in fixed.items() if not re.search(rf"(?:{HONOR})$", w) and not any(n in w for to in whom for n in lore.names[to] if n not in fixed or n == to)}
        shape = re.compile("|".join(f"(?<![{SOLID}]){re.escape(w)}" + ("(?=[、。！？!?…―　」]|$)" if w in plain else f"(?![{SOLID}]|{HONOR})") for w in sorted(fixed, key=len, reverse=True)) or "(?!)")
        for v in self.voices:
            line = next((x for x in self.lines if x.piece.start >= v.piece.start), None)
            text = bare(v.piece.text)
            used = [(to, x[0]) for x in shape.finditer(text) if x[0] not in plain or re.search(f"{HAIL}$", text[:x.start()]) for to in sorted(fixed[x[0]])]
            text = shape.sub(lambda x: "　" * len(x[0]), text)
            # 姓名をそろえて言うのは、名乗りか、話題に出しただけのことが多い。
            used += [(who, word) for who, _, _, word in lore.named(text) if who in targets and not (len(word) > 3 and word.startswith(lore.names[who][0]) and lore.names[who][0] not in fixed)]
            for target, word in used:
                if v.who == target and v.sure or target not in self.cast and not v.who:
                    continue
                row = self.wrong(table, v, target, word)
                if row and line:
                    now = "・".join(f"「{r.say}」" for r in table[row.who, target]["now"]) or "決まっていない"
                    phase = lore.phase(row)
                    when = {"later": f"「{word}」は{row.when}から。" if row.say == word else "", "past": f"「{word}」はもう使わない。" if row.say == word else ""}.get(phase, "")
                    who = lore.name(row.who) if v.who else "この場面の人"
                    if any(x[0] == "lore_never" and x[1] <= line.piece.start + len(line.text) and x[1] >= line.piece.start for x in self.out):
                        continue
                    self.add("lore_call", line, 0, len(line.text), f"{when}{who}は、いま{lore.name(target)}を{now}と呼ぶ（{row.label()}）", row)

    def wrong(self, table, v, target, word):
        """その呼び方が、いまの話し手のものではない時に、根拠になる行を返す。"""
        able = [v.who] if v.who and v.sure else [w for w in self.cast if w != target]
        rows = {s: table[s, target] for s in able if any(table[s, target].values())}
        if any(r.say == word for by in rows.values() for r in by["now"]):
            return None
        guess = [v.who] if v.who in rows else list(rows)
        for s in guess:
            # 本人の、別の時期の呼び方。話し手が不確かでも、書き手が誰のつもりかは分かる。
            for kind in ("later", "past"):
                for r in rows[s][kind]:
                    if r.say == word and rows[s]["now"]:
                        return r
        if v.sure and v.who in rows:
            return next(iter(rows[v.who]["now"]), None) if word not in {r.say for s in self.cast for r in table[s, target]["now"]} or word in self.lore.names[target] else None
        return next((r for by in rows.values() for r in by["now"]), None) if rows and len(rows) == len(able) else None

    # --- 出来事と知識 ----------------------------------------------------------
    def events(self):
        lore = self.lore
        for who in lore.names:
            row = lore.debut(who)
            if row and lore.phase(row) == "later":
                line = next((x for x in self.lines if who in {w for w, *_ in x.people}), None)
                if line and who not in self.cast:
                    a, b = next((a, b) for w, a, b, _ in line.people if w == who)
                    self.add("lore_early", line, a, b, f"{lore.name(who)}の初登場は{row.when}（{row.label()}）", row)
        for row in lore.get("event", None):
            phase = lore.phase(row)
            for line in self.lines if row.words else [self.lines[n] for n in self.where.lines(lore.units(row, self.lexicon))]:
                hit = self.said(row, line)
                if not hit:
                    continue
                a, b, way = hit
                if row.grade in ("guess", "spec", "dropped", "if"):
                    if (way == "said" or row.grade == "spec") and not (row.grade == "if" and row.ver and row.ver == lore.ver.get(row.work)):
                        what = {"guess": "推測を、事実として書いている", "spec": "ゲームの仕様を、作中の事実として書いている", "dropped": "採用されていない設定", "if": "IF の設定"}[row.grade]
                        self.add("lore_unsure", line, a, b, f"{what}：{row.text}（{row.label()}）", row)
                elif phase == "later":
                    if way == "said":
                        self.add("lore_early", line, a, b, f"{row.when}の出来事：{row.text}（{row.label()}）", row)
                elif phase != "unsure" and row.known is not None and way not in ("iffy", "ask", "denied"):
                    who = line.voice.who if line.kind == "say" and line.voice else self.pov if line.kind != "say" else None
                    sure = line.kind != "say" or line.voice and line.voice.sure
                    if who and sure and not lore.aware(row, who) or line.kind == "say" and not sure and not any(lore.aware(row, w) for w in self.cast):
                        self.add("lore_unaware", line, a, b, f"{lore.name(who) if who and sure else 'この場面の人'}は、まだ知らない：{row.text}（{row.label()}）", row)

    # --- 誰がしたことか --------------------------------------------------------
    def doer(self, n, at):
        """n番目の文の、at の位置にある動作をした人。(人物, 確かか)"""
        line = self.lines[n]
        if line.kind == "say":
            for who, a, b, _ in reversed(line.people):
                if b <= at and re.match("[はがも]", line.text[b:]):
                    return who, True
            return (line.voice.who, line.voice.sure) if line.voice and line.voice.who else (None, False)
        inside = [(who, b) for who, _, b, _ in line.people if re.match("(?:たち)?[はがも]", line.text[b:])]
        before = [who for who, b in inside if b <= at]
        if before:
            return before[-1], True
        late = re.match(r"[ぁ-ん]{0,4}のは、?", line.text[at:])
        after = [who for who, a, _, _ in line.people if a >= at]
        if late and after:
            return after[0], True
        for back in range(n - 1, max(-1, n - 5), -1):
            old = self.lines[back]
            if old.kind != "tell":
                continue
            found = [who for who, _, b, _ in old.people if re.match("(?:たち)?[はがも]", old.text[b:])]
            if found:
                return found[-1], old.piece.para == line.piece.para
        return None, False

    def powers(self):
        lore = self.lore
        name = defaultdict(list)
        for r in lore.get("power", None):
            name[r.say].append(r)
        for word, rows in name.items():
            locked = all(lore.phase(r) == "later" for r in rows)
            for n, line in enumerate(self.lines):
                hit = re.search(re.escape(word), line.text)
                if not hit:
                    continue
                if locked:
                    self.add("lore_locked", line, hit.start(), hit.end(), f"「{word}」を使えるのは{rows[0].when}から（{rows[0].label()}）", rows[0])
                    break
                own = re.search(r"([^、。「」\s]{1,8})の$", line.text[:hit.start()])
                if own and any(w in {r.who for r in rows} for w, *_ in lore.named(own[1])) or not USE.match(line.text[hit.end():]):
                    continue
                who, sure = self.doer(n, hit.start())
                if who and sure and who not in {r.who for r in rows}:
                    self.add("lore_locked", line, hit.start(), hit.end(), f"「{word}」は{'・'.join(lore.name(r.who) for r in rows)}の力。{lore.name(who)}は使えない（{rows[0].label()}）", rows[0])
                    break

    # --- 禁じ手 ----------------------------------------------------------------
    def nevers(self):
        for row in self.lore.get("never"):
            if row.who not in self.cast or row.grade not in FIRM:
                continue
            done = positive(row.text)
            for n, line in enumerate(self.lines):
                hit = self.broke(row, done, n, line)
                if hit:
                    self.add("lore_never", line, *hit, f"{self.lore.name(row.who)}は、{row.text}（{row.label()}）", row)
                    break

    def broke(self, row, done, n, line):
        """禁じ手を破っている所。(開始, 終了)"""
        mine = line.kind == "say" and line.voice and line.voice.sure and line.voice.who == row.who
        if row.words:
            hit = self.words(row, line)
            return hit[:2] if hit and hit[2] == "said" and self.doer(n, hit[0]) == (row.who, True) else None
        if done is None:
            return None
        if re.search("名(?:前)?(?:を|で)呼ぶ", done):
            found = [(a, b) for who, a, b, _ in self.lore.named(line.text) if who != row.who] if mine else []
            return found[0] if found else None
        if re.search("謝る|詫びる|謝罪", done):
            hit = SORRY.search(line.text) if mine else None
            return hit and hit.span()
        if re.search("敬語を使う", done):
            hit = POLITE.search(line.text) if mine else None
            return hit and hit.span()
        if re.search("怒鳴る|叫ぶ|声を(?:荒|張)", done):
            hit = SHOUT.search(line.text) if line.kind == "tell" else None
            return hit.span() if hit and self.doer(n, hit.start())[0] == row.who and m.stance(line, *hit.span()) == "said" else None
        key = ("never", row.id)
        if key not in self.lore._kept:
            self.lore._kept[key] = [u for u in m.units(done, self.lore, self.lexicon) if u.kind != "who"]
        want = self.lore._kept[key]
        verb = next((u for u in reversed(want) if u.kind == "verb"), None)
        if line.kind != "tell" or verb is None or not all(m.has(u, line) >= .8 for u in want):
            return None
        at = m.spot(verb, line)
        return at if at and m.stance(line, *at) == "said" and self.doer(n, at[0])[0] == row.who else None

    def run(self):
        self.nevers()
        self.calls()
        self.events()
        self.powers()
        return sorted(self.out, key=lambda x: (x[1], x[0]))

