"""モデルの返事から、必要な部分だけを取り出す。"""
import json
import re

from ..base import ZenithError, parse_json


def document(raw):
    """返事の中の JSON を1つ取り出す。"""
    raw = raw.strip()
    fence = re.search(r"```(?:json)?\s*\n(.*?)\n```", raw, re.S)
    body = fence[1] if fence else raw
    start = min((i for i in (body.find("{"), body.find("[")) if i >= 0), default=-1)
    if start < 0:
        raise ZenithError("返事に JSON が無い")
    try:
        value, _ = json.JSONDecoder().raw_decode(body[start:])
        return value
    except json.JSONDecodeError:
        return parse_json(body[start:], "返事の JSON")


def script(raw):
    """返事の中の台本。最初の節の見出しより前の、題や一言を落とす。"""
    body = raw.strip("\n\r\t ")
    fence = re.search(r"```\w*\n(.*?)\n```", body, re.S)
    body = fence[1] if fence else body
    m = re.search(r"^(?:~ [A-Za-z_]\w* = .*\n+)*==", body, re.M)
    if not m:
        raise ZenithError("返事に、節（== ID）が無い")
    return body[m.start():].strip("\n") + "\n"


def prose(raw):
    """返事の中の本文。囲みや、頭の一言を付けて返すモデルがある。"""
    body = raw.strip("\n\r\t ")  # 全角の字下げは残す
    fence = re.fullmatch(r"```\w*\n(.*?)\n?```", body, re.S)
    body = fence[1] if fence else body
    body = re.sub(r"\A(?:#+[^\n]*\n+)+", "", body.strip("\n"))
    body = re.sub(r"\A[^\n「『　]{0,40}(?:以下|こちら|承知|了解|本文です|執筆します)[^\n]*\n+(?:---+\n+)?", "", body)
    return re.sub(r"\n+---+\s*\Z", "", body).strip("\n") + "\n"
