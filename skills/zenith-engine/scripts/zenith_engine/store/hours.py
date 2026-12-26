"""時間割。誰が、いつ、どこにいたか。場所と道のり、裏で起きた出来事、場面カード、人物の証言から組み立てる。

本当に起きたこと（events と場面カード）と、人物が言ったこと（says）を分けて持つ。食い違いは、嘘か思い違いだと
理由つきで書いてあれば設計、書いてなければ書き間違いとして扱う。
"""
from dataclasses import dataclass, field
import heapq

from ..base import require, shape, strings, text, whole
from .timeline import clock, moment

FALSE = ("lie", "mistake")
SLACK = 5        # 証言の時刻で、ずれとみなさない分


def minute(value):
    """物語の中の通しの分。時刻まで書かれていなければ None。"""
    return round(moment(value)[1] * 1440) if clock(value) is not None else None


def read_places(work):
    for key, p in work.places.items():
        at = f"places.{key}"
        shape(p, "name", "aka in within note", at)
        text(p["name"], at + ".name")
        strings(p.get("aka", []), at + ".aka")
        whole(p.get("within", 0), at + ".within（中を移るのにかかる分）")
        seen, now = {key}, p
        while "in" in now:
            require(now["in"] in work.places, f"{at}.in：places に {now['in']} が無い")
            require(now["in"] not in seen, f"{at}.in：入れ子が循環する")
            seen.add(now["in"])
            now = work.places[now["in"]]
    for row in work.roads:
        shape(row, "from to minutes", "by oneway note", "roads")
        require({row["from"], row["to"]} <= work.places.keys(), f"roads：{row['from']}→{row['to']} が places に無い")
        whole(row["minutes"], f"roads：{row['from']}→{row['to']}")
        require(isinstance(row.get("by", {}), dict), 'roads：by は {"車": 8} の形')
        for how, n in row.get("by", {}).items():
            whole(n, f"roads：{row['from']}→{row['to']}：{how}")


def hours(row, at):
    """time と until の形。終わりが始まりより前なら、書き間違い。"""
    begin, end = moment(row.get("time"), at + "：time"), moment(row.get("until"), at + "：until")
    require(end is None or begin and begin[0] == end[0] and end[1] >= begin[1], f"{at}：until が time より前か、書き方が違う")


def read_events(work):
    for key, e in work.events.items():
        at = f"events.{key}"
        shape(e, "id time who do", "until place by dead note", at)
        text(e["do"], at + ".do")
        hours(e, at)
        require("place" not in e or e["place"] in work.places, f"{at}.place：places に無い")
        require(set(strings(e["who"], at + ".who")) <= work.people.keys(), f"{at}.who：知らない人物がいる")
        require(set(strings(e.get("dead", []), at + ".dead")) <= work.people.keys(), f"{at}.dead：知らない人物がいる")
    for key, s in work.says.items():
        at = f"says.{key}"
        shape(s, "id who text", "whom time place not event edge kind why broken slack note", at)
        text(s["text"], at + ".text")
        hours(s, at)
        require({s["who"], s.get("whom", s["who"])} <= work.people.keys(), f"{at}：知らない人物がいる")
        require("place" not in s or s["place"] in work.places, f"{at}.place：places に無い")
        require("event" not in s or s["event"] in work.events, f"{at}.event：events に無い")
        require("edge" not in s or "event" in s and s["edge"] in ("start", "end"), f"{at}.edge：出来事の始まり（start）か終わり（end）の時刻を言った時だけ書く")
        require("event" in s or "place" in s, f"{at}：何と比べるか（event か place）が要る")
        require(s.get("kind", "lie") in FALSE, f"{at}.kind：lie（嘘）か mistake（思い違い）。本当のことを言っているなら書かない")
        require("kind" not in s or s.get("why"), f"{at}：嘘や思い違いには、why（なぜ事実と違うことを言うか）が要る")
        require(set(strings(s.get("broken", []), at + ".broken")) <= work.facts.keys(), f"{at}.broken：facts に無い")
        whole(s.get("slack", 0), at + ".slack")


@dataclass
class Stay:
    """ある人が、ある間、ある所にいた。"""
    start: int
    end: int
    place: str
    label: str
    by: str = None
    who: list = field(default_factory=list)
    dead: list = field(default_factory=list)

    @property
    def span(self):
        return hm(self.start) + ("" if self.end == self.start else "〜" + hm(self.end))


def hm(n):
    return f"{n // 60 % 24}:{n % 60:02}"


class Hours:
    def __init__(self, work, branch=None):
        self.work, self.lost = work, []
        lineage = work.lineage(branch)
        self.stays = []
        for key, e in work.events.items():
            self._add(e, e.get("place"), "出来事 " + key, e["who"], e.get("dead", []))
        for card in work.cards.values():
            if card.get("branch", work.branch) in lineage:
                self._add(card, self.find(card.get("place")), "場面 " + card["id"], card["cast"], [])
        self.stays.sort(key=lambda s: (s.start, s.end))
        self._far = {}

    def _add(self, row, place, label, who, dead):
        start = minute(row.get("time"))
        if start is None:
            return
        until = minute(row.get("until"))
        if place is None and self.work.places:
            self.lost.append(f"{label}（{row.get('place') or '場所が無い'}）")
        self.stays.append(Stay(start, start if until is None else until, place, label, row.get("by"), who, dead))

    def find(self, value):
        """場所の書き方から ID を引く。名前どおりか、名前を1つだけ含む時。"""
        if not value:
            return None
        names = {n: k for k, p in self.work.places.items() for n in (k, p["name"], *p.get("aka", []))}
        if value in names:
            return names[value]
        hit = [n for n in names if len(n) > 1 and n in value]
        best = {names[n] for n in hit if not any(n != m and n in m for m in hit)}
        return best.pop() if len(best) == 1 else None

    def above(self, place):
        out = [place]
        while "in" in self.work.places[out[-1]]:
            out.append(self.work.places[out[-1]]["in"])
        return out

    def same(self, a, b):
        """同じ所か、片方がもう片方の中。"""
        return a in self.above(b) or b in self.above(a)

    def far(self, a, b, by=None):
        """a から b までの分。道を書いていない、乗り物の速さが分からない時は None。by="?" は、いちばん速い手段。"""
        if self.same(a, b):
            return 0
        if (a, b, by) not in self._far:
            self._far[a, b, by] = self._walk(a, b, by)
        return self._far[a, b, by]

    def _walk(self, a, b, by):
        roads, places, known = {}, self.work.places, by in (None, "?")
        for r in self.work.roads:
            n = min(r["minutes"], *r.get("by", {}).values()) if by == "?" and r.get("by") else r.get("by", {}).get(by, r["minutes"])
            known |= by in r.get("by", {})
            roads.setdefault(r["from"], []).append((r["to"], n))
            if not r.get("oneway"):
                roads.setdefault(r["to"], []).append((r["from"], n))
        if not known:
            return None
        for key, p in places.items():
            if "in" in p:
                # 中の2か所を移ると within 分。外へ出るだけなら、建物からの道のりに含める。
                roads.setdefault(key, []).append((p["in"], 0))
                roads.setdefault(p["in"], []).append((key, 0))
        shared = [x for x in self.above(a) if x in self.above(b)]
        limit = places[shared[0]].get("within") if shared else None
        if shared:
            for key in shared:
                roads.pop(key, None)
        best, heap = {}, [(0, a)]
        while heap:
            n, here = heapq.heappop(heap)
            if here == b:
                return n if limit is None else min(n, limit)
            if here in best:
                continue
            best[here] = n
            for there, m in roads.get(here, []):
                heapq.heappush(heap, (n + m, there))
        return limit

    def of(self, who):
        return [s for s in self.stays if who in s.who]

    def died(self, who):
        return next((s for s in self.stays if who in s.dead), None)

    # --- 移動 --------------------------------------------------------------
    def clashes(self):
        """間に合わない移動、同じ時刻の2か所、死んだ後の登場。→ [(規則, 人物, 前, 後, 説明)]"""
        out, done = [], set()
        for who in self.work.people:
            grave, last = self.died(who), None
            for s in self.of(who):
                if grave and s is not grave and s.start >= grave.end:
                    out.append(("dead_moves", who, grave, s, f"{grave.label}（{grave.span}）で死んでいる"))
                    continue
                if last and last.place and s.place:
                    need, room = self.far(last.place, s.place, s.by), s.start - last.end
                    where = f"{self.name(last.place)} {last.span} → {self.name(s.place)} {s.span}"
                    if not self.same(last.place, s.place) and (room < 0 or room == 0 and need != 0):
                        out.append(("two_places", who, last, s, where))
                    elif need is not None and 0 <= room < need:
                        out.append(("travel_short", who, last, s, f"{where}。{s.by or '歩き'}で{need}分の道に、{room}分しか無い"))
                if last is None or s.end >= last.end:
                    last = s
        return [x for x in out if not ((k := (x[0], x[2].label, x[3].label)) in done or done.add(k))]

    # --- 証言 --------------------------------------------------------------
    def bars(self, who, place, t, slack=SLACK):
        """その時刻（前後 slack 分）に、そこにいられないわけ。いられるなら None。"""
        mine = [s for s in self.of(who) if s.place]
        if any(self.same(s.place, place) and s.start - slack <= t <= s.end + slack for s in mine):
            return None
        grave = self.died(who)
        if grave and t > grave.end:
            return grave
        inside = next((s for s in mine if s.start <= t <= s.end), None)
        if inside:
            return inside

        def stop(now):
            for s in mine:
                gap = s.start - now if now < s.start else now - s.end if now > s.end else 0
                need = self.far(s.place, place, "?") if now > s.end else self.far(place, s.place, "?")
                if need is not None and need > gap:
                    return s
            return None
        found = [stop(t + d) for d in range(-slack, slack + 1)]
        return found[slack] if all(found) else None

    def seen(self, who, place, t, slack=0):
        """その時刻にそこにいたと、時間割から言い切れる所。"""
        return next((s for s in self.of(who) if s.place and self.same(s.place, place) and s.start - slack <= t <= s.end + slack), None)

    def weigh(self, row):
        """証言を、時間割と比べる。→ (True 合う・False 食い違う・None 決められない, 説明)"""
        who, slack, t = row.get("whom", row["who"]), row.get("slack", SLACK), minute(row.get("time"))
        if "event" in row:
            e = self.work.events[row["event"]]
            start, end = minute(e["time"]), minute(e.get("until"))
            end = start if end is None else end
            if "place" in row and "place" in e and not self.same(row["place"], e["place"]):
                return False, f"出来事 {e['id']} は {self.name(e['place'])}"
            if t is None or start is None:
                return None, ""
            start, end = (start, start) if row.get("edge") == "start" else (end, end) if row.get("edge") == "end" else (start, end)
            fits = start - slack <= t <= end + slack if row.get("kind") is None else start <= t <= end
            return fits, f"出来事 {e['id']} は {hm(start)}" + (f"〜{hm(end)}" if end != start else "")
        if t is None:
            return None, ""
        if row.get("not"):
            spot = self.seen(who, row["place"], t)
            return (False, f"{spot.label}（{spot.span}）で、{self.name(spot.place)}にいる") if spot else (None, "")
        bar = self.bars(who, row["place"], t, slack)
        if bar:
            return False, f"{bar.label}（{bar.span}）" + ("で死んでいる" if who in bar.dead and t > bar.end else f"は {self.name(bar.place)}")
        return (True if self.seen(who, row["place"], t) else None), ""

    def name(self, place):
        return self.work.places[place]["name"] if place else "？"


__all__ = ["FALSE", "SLACK", "Hours", "Stay", "hm", "hours", "minute", "read_events", "read_places"]
