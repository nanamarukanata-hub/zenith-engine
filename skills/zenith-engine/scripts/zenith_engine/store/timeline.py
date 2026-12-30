"""位置・時刻・範囲の読み方。"""
from datetime import datetime
from functools import lru_cache
import re
import unicodedata

from ..base import ZenithError, require, whole


def place(value, where="位置"):
    """章と場面。3 も [3, 1] も "3.1" も受ける。"""
    if type(value) is tuple and len(value) == 2 and type(value[0]) is int and type(value[1]) is int and 0 <= value[0] <= 10**9 and 0 <= value[1] <= 10**9:
        return value
    if type(value) is int:
        return (whole(value, where), 0)
    if isinstance(value, str):
        m = re.fullmatch(r"(\d+)(?:[.\-](\d+))?|c(\d+)s(\d+)", value)
        require(m, f"{where}：3 か 3.1 の形で書く（{value!r}）")
        a, b, c, d = m.groups()
        return (int(a), int(b or 0)) if a else (int(c), int(d))
    require(isinstance(value, (list, tuple)) and len(value) == 2, f"{where}：[章, 場面] の形で書く")
    return (whole(value[0], where), whole(value[1], where))


def moment(value, where="time"):
    """物語の中の時刻。比べられる数にする。'D12 16:40'、'12日 16:40'、'1923-09-01 11:58'、数。"""
    if value is None:
        return None
    if type(value) in (int, float):
        return ("n", float(value))
    require(isinstance(value, str), f"{where}：時刻の形が違う")
    m = re.fullmatch(r"(?:D(-?\d+)|(-?\d+)日目?)(?:\s+(\d{1,2}):(\d{2}))?", value.strip())
    if m:
        day, hour, minute = int(m[1] or m[2]), int(m[3] or 0), int(m[4] or 0)
        require(hour < 30 and minute < 60, f"{where}：時刻の範囲を外れている（{value}）")
        return ("n", day + (hour * 60 + minute) / 1440)
    for form in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            d = datetime.strptime(value.strip(), form)
            return ("d", d.toordinal() + (d.hour * 60 + d.minute) / 1440)
        except ValueError:
            continue
    raise ZenithError(f"{where}：'D12 16:40'、'12日 16:40'、'1923-09-01 11:58'、数のどれかで書く（{value!r}）")


def clock(value):
    """時刻のうち、その日の何時か。書かれていなければ None。"""
    m = re.search(r"(\d{1,2}):(\d{2})", value) if isinstance(value, str) else None
    return int(m[1]) * 60 + int(m[2]) if m else None


def span(value, where):
    require(isinstance(value, list) and len(value) == 2 and all(type(v) is int for v in value) and 1 <= value[0] <= value[1],
            f"{where}：[下限, 上限] を整数で書く")
    return value


def upto(value):
    """章だけの指定は、その章の終わりまでを含む。"""
    chapter, scene = place(value)
    return (chapter, scene or 10**9)


def tag(value):
    chapter, scene = place(value)
    return f"第{chapter}章" + (f" 場面{scene}" if scene else "")


DIGITS = {c: i for i, c in enumerate("〇一二三四五六七八九")}
END = 10**9


def _arabic(m):
    total, now = 0, None
    for ch in m[0]:
        if ch in DIGITS:
            now = (now or 0) * 10 + DIGITS[ch]
        else:
            total += (1 if now is None else now) * {"十": 10, "百": 100, "千": 1000}[ch]
            now = None
    return str(total + (now or 0))


def _plain(value):
    return re.sub("[〇一二三四五六七八九十百千]+", _arabic, unicodedata.normalize("NFKC", str(value)))


def point(value, where="時点"):
    """原作の中の位置。12、'第12話'、'第4章 第2節'、'Ver.2.1' を、比べられる数の並びにする。書かれていなければ None。"""
    if value in (None, ""):
        return None
    require(type(value) in (int, float, str), f"{where}：時点の形が違う（{value!r}）")
    plain = _plain(value)
    found = re.findall(r"\d+", plain)
    require(found, f"{where}：第12話、第4章 第2節、2.1 のように、数で比べられる形で書く（{value!r}）")
    vague = re.search(r"(?<!\d)(?<!\d\.)(\d{1,3})\.0(\d+)(?![\d.])", plain)
    require(not vague, vague and f"{where}：{vague[0]} は、{vague[1]}.{int(vague[2])} と区別できない。第{vague[1]}話 第{int(vague[2])}節 のように、単位を付けて書く（{value!r}）")
    return tuple(map(int, found))


def tick(value, where="clocks"):
    """原作の時計。時点だけか、{"at": 時点, "ver": 版}。(比べられる時点, 版, 書いてある通りの時点) を返す。"""
    if isinstance(value, dict):
        require(set(value) <= {"at", "ver"}, f"{where}：書けるのは at と ver だけ")
        require(isinstance(value.get("ver", ""), str), f"{where}：ver は文字列")
        return point(value.get("at"), where), value.get("ver", ""), str(value.get("at") or "")
    return point(value, where), "", "" if value is None else str(value)


def reached(at, now):
    """now までに at が来ているか。「第4章」までと言えば、第4章の終わりまでを含む。どちらかが無ければ、来ているとみなす。"""
    return at is None or now is None or at <= (*now, END)


PART = re.compile(r"(?:(version|ver|episode|ep|volume|vol|chapter|ch|season|act)\.?\s*)?\d+\s*(話|回|章|巻|節|部|幕|場|編|期|年|月|日|シーズン)?", re.I)
SAME = {"ver": "版", "version": "版", "ep": "話", "episode": "話", "回": "話", "vol": "巻", "volume": "巻", "ch": "章", "chapter": "章", "season": "期", "シーズン": "期", "act": "幕"}


@lru_cache(4096)
def _parts(value):
    """[(数, 単位)]。単位が書かれていなければ、空。"""
    units = [(m[1] or m[2] or "").lower() for m in PART.finditer(_plain(value))]
    return list(zip(point(value), (SAME.get(u, u) for u in units), strict=True))


def _stage(at, now):
    try:
        mine, limit = _parts(at), _parts(now)
    except ZenithError:
        return "unsure"
    for (a, unit), (b, other) in zip(mine, limit, strict=False):
        if unit and other and unit != other:
            return "unsure"
        if a != b:
            return "later" if a > b else "in"
    return "unsure" if len(mine) < len(limit) else "in"


def stage(at, now):
    """書いてある通りの時点 at は、上限 now までに入るか。in 入る／later 先の話／unsure 決められない。

    決められないのは、時点が無い、数で読めない、単位が違う（第2巻 と 第12話）、上限のほうが細かい（第3話 と 第3話 第5節）時。
    """
    if now in (None, ""):
        return "in"
    found = {_stage(x, str(now)) for x in re.split("[〜～~]|から", str(at or "")) if x.strip()}
    return found.pop() if len(found) == 1 else "unsure"


def ended(until, now):
    """now の時点で、until を過ぎているか。until が「第4章」なら、第4章の間はまだ続いている。"""
    return until is not None and now is not None and now > (*until, END)
