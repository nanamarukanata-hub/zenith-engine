"""位置・時刻・範囲の読み方。"""
from datetime import datetime
import re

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
