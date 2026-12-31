"""どの層からも使う、入出力と形の検査。"""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from stat import S_ISREG
import tempfile
import time
import unicodedata

LIMIT = 16 * 1024 * 1024
UMASK = os.umask(0)
os.umask(UMASK)


class ZenithError(ValueError):
    """利用者が直せる誤り。文面をそのまま表示する。"""


def require(ok, message):
    if not ok:
        raise ZenithError(message)


def text(value, where="値"):
    require(isinstance(value, str) and value.strip() and "\x00" not in value, f"{where}：空でない文字列が要る")
    return value


def ident(value, where="ID"):
    require(isinstance(value, str) and value not in (".", "..") and re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", value),
            f"{where}：英数字と _ . - だけで64字以内（{value!r}）")
    return value


def whole(value, where="数", low=0):
    require(type(value) is int and low <= value <= 10**9, f"{where}：{low}以上の整数が要る（{value!r}）")
    return value


def strings(value, where="一覧"):
    require(isinstance(value, list), f"{where}：配列が要る")
    return [text(v, where) for v in value]


def shape(obj, required, optional="", where="項目"):
    """項目名の打ち間違いを黙って通さない。"""
    require(isinstance(obj, dict), f"{where}：オブジェクトが要る")
    must, may = set(required.split()), set(optional.split())
    missing, extra = sorted(must - obj.keys()), sorted(obj.keys() - must - may)
    require(not missing, f"{where}：{'、'.join(missing)} が無い")
    require(not extra, f"{where}：知らない項目 {'、'.join(extra)}")
    return obj


def norm(value):
    """全角・半角、大文字・小文字、空白の違いを消した比較用の形。"""
    return "".join(unicodedata.normalize("NFKC", value).casefold().split())


def digest(value):
    raw = value if isinstance(value, bytes) else (
        value.encode("utf-8") if isinstance(value, str)
        else json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8"))
    return sha256(raw).hexdigest()


def regular(path):
    """通常のファイルか。リンクは数えない。"""
    try:
        return S_ISREG(os.lstat(path).st_mode)
    except (OSError, ValueError):
        return False


def read_text(path, limit=LIMIT):
    path = Path(path)
    require(regular(path), f"{path}：通常のファイルが無い")
    with path.open("rb") as stream:
        # 上限の大きさで読むと、Windows では、その分の場所を毎回確保する。先に大きさを見て、要る分だけ読む。
        room = min(limit, os.fstat(stream.fileno()).st_size) + 1
        data = stream.read(room)
        if len(data) == room <= limit:          # 見た後に伸びていた
            data += stream.read(limit + 1 - room)
    require(len(data) <= limit, f"{path}：{limit // 1048576}MB を超えている")
    try:
        return data.decode("utf-8-sig").replace("\r\n", "\n")
    except UnicodeDecodeError:
        raise ZenithError(f"{path}：UTF-8 ではない") from None


def _distinct(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "同じ項目名が2度ある")
    return result


def parse_json(raw, where="JSON"):
    try:
        return json.loads(raw, object_pairs_hook=_distinct)
    except json.JSONDecodeError as error:
        raise ZenithError(f"{where}：JSON として読めない（{error.lineno}行 {error.colno}字：{error.msg}）") from None
    except ZenithError as error:
        raise ZenithError(f"{where}：{error}") from None


def load(path):
    return parse_json(read_text(path), str(path))


def swap(name, path, wait=2.0):
    """name を path に置き換える。Windows では、ほかの窓が読んでいる間だけ断られるので、少し待ってやり直す。"""
    limit = time.monotonic() + wait
    while True:
        try:
            return os.replace(name, path)
        except PermissionError:
            if os.name != "nt" or time.monotonic() > limit:
                raise
            time.sleep(0.02)


def write_text(path, value):
    """途中で止まっても、壊れたファイルを残さない。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=".zenith-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(value)
        # mkstemp は本人だけが読める形で作る。元のファイルか、いつもの新規ファイルと同じ許可に戻す。
        os.chmod(name, path.stat().st_mode & 0o777 if path.exists() else 0o666 & ~UMASK)
        swap(name, path)
    except BaseException:
        if os.path.exists(name):
            os.unlink(name)
        raise


def section(name, title):
    """guide/<name>.md の「## title」の中身。書き手へ渡す資料は、本体と一緒に配る。"""
    raw = read_text(Path(__file__).with_name("guide") / f"{name}.md")
    m = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", raw, re.M | re.S)
    require(m, f"{name}.md に「{title}」の節が無い")
    return m[1].strip()


def rows(value):
    """差分が読めるよう、入れ物は開き、中の1件は1行に収める。"""
    def line(v):
        return json.dumps(v, ensure_ascii=False, separators=(", ", ": "))

    out = ["{"]
    items = list(value.items())
    for i, (key, inner) in enumerate(items):
        comma = "," if i < len(items) - 1 else ""
        if isinstance(inner, list) and inner and isinstance(inner[0], dict):
            out += [f"  {line(key)}: ["] + ["    " + line(v) + ("," if j < len(inner) - 1 else "")
                                           for j, v in enumerate(inner)] + [f"  ]{comma}"]
        elif isinstance(inner, dict) and inner and all(isinstance(v, dict) for v in inner.values()):
            pairs = list(inner.items())
            out += [f"  {line(key)}: {{"] + [f"    {line(k)}: {line(v)}" + ("," if j < len(pairs) - 1 else "")
                                             for j, (k, v) in enumerate(pairs)] + [f"  }}{comma}"]
        else:
            out.append(f"  {line(key)}: {line(inner)}{comma}")
    return "\n".join(out + ["}"]) + "\n"


def save(path, value):
    write_text(path, rows(value))
