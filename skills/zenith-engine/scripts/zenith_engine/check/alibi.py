"""時間割と照らす検査。移動が間に合うか、証言が合うか、嘘は見破れるか、思い込みは解けるか。小説・台本・卓で同じ物を使う。"""
from datetime import date
import re

from ..lang.kana import number
from ..lang.speakers import selves
from ..lang.text import bare
from ..store.hours import SLACK, Hours, hm, minute
from ..store.state import fold
from ..store.timeline import clock, moment, place, tag
from .rules import make

N = "[0-9０-９〇一二三四五六七八九十]+"
TIME = re.compile(rf"(午前|午後|朝|昼|夕方|夜|深夜)?の?(?<![0-9０-９〇一二三四五六七八九十])(?:({N})時(?!間|計|代|期)(?:(半)|({N})分)?|(\d{{1,2}})[:：](\d{{2}}))(過ぎ|前)?")
DAY = [(re.compile("一昨日|おととい"), -2), (re.compile("昨日|昨夜|昨晩|ゆうべ|きのう|前の晩"), -1)]
OTHER_DAY = re.compile(r"明日|あした|明後日|翌|今度|来週|来月|来年|去年|昨年|先週|先月|先日|おととし|[〇一二三四五六七八九十0-9]+(?:日|年|か月|週間)前|あの(?:日|年|夏|冬)|いつも|毎|昔|以前|子どもの頃")
WAS = re.compile(r"(?:い|お|居)(?:た|ました|りました)|いらっしゃ|(?:見|会|出|着|寄|戻|入|来|待|行|寝|飲|食べ|読)[ぁ-ん]{0,4}(?:た|だ)|離れて(?:い|お)|過ご|(?:し|って|んで)(?:た|いた|いました|おりました)")
NOT = re.compile(r"(?:い|居|行|近づ|入|寄)[ぁ-んっ]{0,5}(?:なかった|ていない|ていません|ませんでした|てない|ておらん|ておりません)|いなかった")
LOOSE = re.compile(r"もし|たら|れば|(?:[たるいの]|だった)なら|だろう|でしょう|はず|らしい|そうだ|そうです|そうね|かも|と(?:言|い|聞|書)|って(?:言|聞)|みたい|ようだ|つもり|ように|ないと|までに|誰が|どこ|誰です|誰だ|誰も|何を|なぜ")
ASKS = re.compile(r"か[。？?」]*$|[？?][」]*$")
ROAD = re.compile(rf"({N})分(半)?")
ROUGH = 15       # 「八時ごろ」「八時過ぎ」の幅
RIDE = re.compile(r"車|馬|舟|船|汽車|電車|自転車|バス|飛|泳|走")


def person(text, work, me, told):
    """その文で、誰がいた話か。名前が出ていればその人、台詞に名前が無ければ話し手。2人以上なら決めない。"""
    hits = {}
    for who in work.people:
        for name in work.names(who):
            if m := re.search(rf"{re.escape(name)}(?:さん|さま|様|君|くん|ちゃん|殿|先生)?(?=[はがもをのと、]|なら、)", text):
                hits[who] = text[m.end():m.end() + 1]
                break
    if len(hits) == 1:
        who, mark = next(iter(hits.items()))
        # 「久我の部屋に」「久我と会った」だけでは、久我がいた話とは決めない。
        return who if mark in "はがもをな、" and not (me and selves(text)) else None
    return me if not hits and not told else None


def when(m, now, text, hours):
    """文の中の時刻を、通しの分の候補にする。午前と午後が書かれていなければ、場面から見て直前のほう。"""
    hour, minutes = (int(m[5]), int(m[6])) if m[5] else (number(m[2]), 30 if m[3] else number(m[4]) if m[4] else 0)
    if hour is None or minutes is None or hour > 29 or minutes > 59:
        return []
    back = next((n for pattern, n in DAY if pattern.search(text)), None)
    day = (now // 1440 + (back or 0)) * 1440
    word = m[1]
    if word in ("午後", "夕方", "夜", "昼") and hour < 12:
        around = [hour + 12]
    elif word or m[5] or hour > 12:
        around = [hour]
    else:
        around = [hour, hour + 12]
    spots = [day + h * 60 + minutes for h in around]
    if back is None:
        past = [t for t in spots if t <= now]
        return [max(past) if past else spots[0] - 1440]
    # 前の日の話で、午前と午後のどちらか書かれていなければ、時間割に載っている時間帯のほう。どちらもなら、両方で確かめる。
    inside = [t for t in spots if any(s.start - 60 <= t <= s.end + 60 for s in hours.stays)]
    return inside if len(inside) == 1 else spots


def spots(text, hours):
    """文に出る場所。長い名前を先に見る。→ [(ID, 始まり, 終わり)]"""
    names = sorted(((n, k) for k, p in hours.work.places.items() for n in (p["name"], *p.get("aka", []))), key=lambda x: -len(x[0]))
    out = []
    for name, key in names:
        for m in re.finditer(re.escape(name), text):
            if not any(a < m.end() and m.start() < b for _, a, b in out):
                out.append((key, m.start(), m.end()))
    return sorted(out, key=lambda x: x[1])


def declared(work, speaker, whom, place, t):
    """作者が、嘘か思い違いだと決めてある証言か。"""
    for s in work.says.values():
        if s["who"] == speaker and "kind" in s and s.get("whom", s["who"]) == whom:
            said = minute(s.get("time"))
            home = s.get("place") or work.events.get(s.get("event"), {}).get("place")
            if home == place and (said is None or abs(said - t) <= max(ROUGH, s.get("slack", 0))):
                return True
    return False


def words(page, view, voices, hours):
    """本文が言う時刻と場所、道のりを、時間割と比べる。"""
    work, card, found = view.work, view.card, []
    now = minute(card.get("time"))
    sure = {v.piece.start: v.who for v in voices if v.sure}
    says = {p.start: p for p in page.pieces if p.kind == "say"}
    for s in page.sentences:
        if s.kind == "think":
            continue
        home = next((a for a, p in says.items() if a <= s.start < p.end), None)
        me, told = sure.get(home), s.kind == "tell"
        body = bare(s.text) if not told else s.text
        where = spots(body, hours)
        if not where:
            continue
        found += road(s, body, where, view, hours)
        times = [m for m in TIME.finditer(body)]
        if now is None or len(times) != 1 or len({k for k, *_ in where}) != 1 or OTHER_DAY.search(body) or LOOSE.search(body) or ASKS.search(body):
            continue
        whom, spot = person(body, work, me, told), where[0][0]
        if whom is None or not told and me is None:
            continue
        no = bool(NOT.search(body))
        if not no and not WAS.search(body):
            continue
        ways = when(times[0], now, body, hours)
        if not ways or any(t > now + SLACK for t in ways):
            continue
        slack = ROUGH if times[0][7] or re.search("頃|ごろ|くらい|ぐらい", body[times[0].end():times[0].end() + 3]) else SLACK
        why = []
        for t in ways:
            fits, note = judge(hours, whom, spot, t, slack, no)
            if fits is not False:
                break
            why.append(note)
        else:
            if not any(declared(work, me, whom, spot, t) for t in ways):
                found.append(make("testimony_off", s.start, s.text[:60], f"{work.name(whom)}・{hours.name(spot)}・{hm(ways[-1])}。{why[-1]}", end=s.end))
    return found


def judge(hours, who, place, t, slack, no):
    if no:
        spot = hours.seen(who, place, t)
        return (False, f"{spot.label}（{spot.span}）で、{hours.name(spot.place)}にいる") if spot else (None, "")
    bar = hours.bars(who, place, t, slack)
    if not bar:
        return True, ""
    dead = who in bar.dead and t > bar.end
    return False, f"{bar.label}（{bar.span}）" + ("で死んでいる" if dead else f"は {hours.name(bar.place)}")


def road(s, body, where, view, hours):
    """「AからBまで、歩いて五分」が、書いてある道のりと合うか。"""
    m = ROAD.search(body)
    n = m and number(m[1])
    if not n or LOOSE.search(body) or ASKS.search(body) or TIME.search(body) or re.search(r"[はもと](?:かから|かかり(?:ま)?せん)", body[m.end():]):
        return []
    ends = [k for k, _, b in where if re.match("から|まで|へ", body[b:])]
    if len(where) == 1 and re.search(r"ここから|ここまで", body):
        here = hours.find(view.card.get("place"))
        ends = [here, *ends] if here else ends
    if len(ends) != 2 or not any(re.match("から", body[b:]) for _, _, b in where) and "ここから" not in body:
        return []
    ways = {how for r in hours.work.roads for how in r.get("by", {})}
    ride = next((w for w in sorted(ways, key=len, reverse=True) if w in body), None)
    if ride is None and RIDE.search(re.sub("|".join(re.escape(body[a:b]) for _, a, b in where), "", body)):
        return []
    need = hours.far(ends[0], ends[1], ride)
    if need is None or need == 0 or need * .6 <= n + (0.5 if m[2] else 0) <= max(need * 1.6, need + 3):
        return []
    return [make("road_mismatch", s.start, s.text[:60], f"{hours.name(ends[0])}→{hours.name(ends[1])}は、{ride or '歩き'}で{need}分", end=s.end)]


def plans(work, hours=None, extra=()):
    """設計図の食い違い。→ [{rule, detail, labels}]。labels は、関わる場面と出来事。"""
    hours, out = hours or Hours(work), []
    for rule, who, a, b, detail in hours.clashes():
        out.append(dict(rule=rule, detail=f"{work.name(who)}：{detail}", labels=[a.label, b.label]))
    end = fold(work, extra=extra)
    for key, row in work.says.items():
        fits, why = hours.weigh(row)
        line = f"{key} {work.name(row['who'])}「{row['text']}」"
        if "kind" not in row:
            if fits is False:
                out.append(dict(rule="testimony_off", detail=f"{line}。{why}", labels=[key]))
            continue
        if fits:
            out.append(dict(rule="testimony_fits", detail=line, labels=[key]))
        clues = [f for f in row.get("broken", []) if f in end.reader or any(f in end.knows[w] for w in work.people if w != row["who"])]
        if not clues:
            out.append(dict(rule="lie_unbroken", detail=line + ("。broken の事実を、本人しか知らない" if row.get("broken") else "。broken（見破る手がかり）が無い"), labels=[key]))
    return out


def beliefs(work, extra):
    """思い込みの設計。→ [{rule, detail, labels}]"""
    from ..store.view import View
    out, end = [], fold(work, extra=extra)
    for card in work.cards.values():
        if card.get("mislead"):
            view = View(work, card, extra=[r for r in extra if place(r["at"]) < place(card["at"])])
            out += [dict(rule=p["rule"], detail=p["detail"], labels=["場面 " + card["id"]]) for p in view.false]
    for fact, row in end.beliefs.get("reader", {}).items():
        out.append(dict(rule="belief_open", detail=f"{fact}：読者は「{row['as']}」と思ったまま（{tag(row['at'])}から）" if row["at"] else f"{fact}：「{row['as']}」", labels=["場面 " + row["by"]]))
    return out


def scene(work, card):
    """この場面に関わる、設計図の食い違い。検査と執筆の票が、書く前に止めるために使う。"""
    if not (work.places or work.events or work.says or card.get("mislead")):
        return []
    from .gap import planned
    mine, extra = "場面 " + card["id"], planned(work)
    return [make(r["rule"], None, "", r["detail"]) for r in [*plans(work, extra=extra), *beliefs(work, extra)] if mine in r["labels"] and r["rule"] != "belief_open"]


def check(page, view, voices):
    return [*scene(view.work, view.card), *(words(page, view, voices, Hours(view.work, view.branch)) if view.work.places else [])]


def report(work):
    """時間割の全体。表と、食い違い。"""
    from .gap import planned
    hours, extra = Hours(work), planned(work)
    dated = any(moment(r.get("time")) and moment(r["time"])[0] == "d" for r in [*work.events.values(), *work.cards.values()])
    rows = [dict(time=s.span, day=date.fromordinal(s.start // 1440).isoformat() if dated else f"{s.start // 1440}日目", place=hours.name(s.place), who=[work.name(w) for w in s.who], what=s.label)
            for s in hours.stays]
    found = [make(r["rule"], None, "", r["detail"]) for r in [*plans(work, hours, extra), *beliefs(work, extra)]]
    unseen = [f"場所が places に無いので、移動を見ていない：{x}" for x in hours.lost]
    gaps = {(a.place, b.place) for who in work.people for a, b in zip(hours.of(who), hours.of(who)[1:], strict=False) if a.place and b.place and hours.far(a.place, b.place, "?") is None}
    unseen += [f"道のりが書かれていない：{hours.name(a)}→{hours.name(b)}" for a, b in sorted(gaps)]
    unseen += [f"時刻が無いので、比べていない：{k}" for k, e in work.events.items() if clock(e["time"]) is None]
    return dict(rows=rows, findings=found, unseen=unseen)


def table(result):
    out, day = [], None
    for r in result["rows"]:
        if r["day"] != day:
            day = r["day"]
            out.append(f"■ {day}")
        out.append(f"  {r['time']:<12}{r['place']}　{'・'.join(r['who'])}　（{r['what']}）")
    out += ["", "■ 食い違い", *(f"  {f['title']}　{f['detail']}\n    → {f['fix']}" for f in result["findings"])] if result["findings"] else ["", "食い違いは無い"]
    out += ["", "■ 見ていないこと", *(f"  {x}" for x in result["unseen"])] if result["unseen"] else []
    return "\n".join(out)
