"""位置・時刻・範囲の読み方。"""
from datetime import datetime
import re
import unicodedata

from ..base import ZenithError, require, whole


def place(value, where="位置"):
    """章と場面。3 も [3, 1] も "3.1" も受ける。"""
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


def point(value, where="時点"):
    """原作の中の位置。12、'第12話'、'第4章 第2節'、'Ver.2.1' を、比べられる数の並びにする。書かれていなければ None。"""
    if value in (None, ""):
        return None
    require(type(value) in (int, float, str), f"{where}：時点の形が違う（{value!r}）")
    found = re.findall(r"\d+", re.sub("[〇一二三四五六七八九十百千]+", _arabic, unicodedata.normalize("NFKC", str(value))))
    require(found, f"{where}：第12話、第4章 第2節、2.1 のように、数で比べられる形で書く（{value!r}）")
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


def ended(until, now):
    """now の時点で、until を過ぎているか。until が「第4章」なら、第4章の間はまだ続いている。"""
    return until is not None and now is not None and now > (*until, END)
