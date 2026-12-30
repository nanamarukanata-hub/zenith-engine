"""作品を書き換える間の、錠と控え。

錠：書き換えるのは、いつも1つだけ。ほかの窓やツールからの書き込みは、終わるのを待つ。錠は zenith.json に掛け、作品にファイルを増やさない。
控え：書き換える前の中身を .zenith-undo.json に残し、終わったら消す。途中で落ちて控えが残っていれば、次に作品を開いた時に、書き換える前へ戻す。
"""
from base64 import b64decode, b64encode
from contextlib import contextmanager
import errno
import json
import os
from pathlib import Path
import tempfile
import threading
import time

from ..base import ZenithError, load, require, swap, write_text

UNDO = ".zenith-undo.json"
WAIT = 10.0
BUSY = {errno.EAGAIN, errno.EACCES, errno.EDEADLK, getattr(errno, "EDEADLOCK", errno.EDEADLK)}
FAR = 1 << 30           # Windows の錠は、掛けた所を読めなくする。中身の無い先の1字に掛ける
_mine = threading.local()

try:
    import fcntl

    def _lock(stream):
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock(stream):
        fcntl.flock(stream, fcntl.LOCK_UN)
except ImportError:
    import msvcrt

    def _lock(stream):
        stream.seek(FAR)
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)

    def _unlock(stream):
        stream.seek(FAR)
        msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def _grab(stream, wait):
    limit = time.monotonic() + wait
    while True:
        try:
            _lock(stream)
            return True
        except OSError as error:
            if error.errno not in BUSY:
                return False        # 錠の無い置き場所（一部のネットワークドライブ）
            if time.monotonic() > limit:
                raise ZenithError("ほかの zenith が、この作品に書き込んでいる。終わってから、もう一度") from None
            time.sleep(0.02)


@contextmanager
def exclusive(root, wait=None):
    """この作品を書き換えるのを、1つだけにする。中で重ねて使ってよい。"""
    root = Path(root).resolve()
    held = _mine.__dict__.setdefault("held", set())
    if root in held:
        yield
        return
    with (root / "zenith.json").open("rb") as stream:
        locked = _grab(stream, WAIT if wait is None else wait)
        held.add(root)
        try:
            recover(root)
            yield
        finally:
            held.discard(root)
            if locked:
                _unlock(stream)


def settle(root):
    """読む前に、書きかけを片付ける。書いている最中なら終わるのを待ち、落ちた跡なら元へ戻す。"""
    if (Path(root) / UNDO).is_file():
        with exclusive(root):
            pass


def _restore(path, row):
    if row is None:
        path.unlink(missing_ok=True)
    elif "size" in row:
        if path.is_file() and path.stat().st_size > row["size"]:
            with path.open("r+b") as stream:
                stream.truncate(row["size"])
    else:
        data = b64decode(row["data"])
        if path.is_file() and path.read_bytes() == data and path.stat().st_mode & 0o777 == row["mode"]:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(dir=path.parent, prefix=".zenith-")
        try:
            with os.fdopen(handle, "wb") as stream:
                stream.write(data)
            os.chmod(name, row["mode"])
            swap(name, path)
        finally:
            Path(name).unlink(missing_ok=True)


def recover(root):
    """控えのとおりに、書き換える前へ戻す。何度やっても同じになる。"""
    note = Path(root) / UNDO
    if not note.is_file():
        return False
    for name, row in reversed(list(load(note)["files"].items())):
        _restore(Path(root) / name, row)
    note.unlink()
    return True


def _keep(path):
    with path.open("r+b") as stream:
        os.fsync(stream.fileno())


@contextmanager
def rollback_files(root, paths, grown=()):
    """全部書き終えるか、全部元のままか。grown は後ろに足すだけのファイルで、長さだけを控える。"""
    root, before = Path(root).resolve(), {}
    grown = {Path(p) for p in grown}
    with exclusive(root):       # 控えは、錠を取ってから。待っている間に、ほかの窓が書き終えているかもしれない
        for path in dict.fromkeys(map(Path, [*paths, *grown])):
            require(not path.is_symlink() and (not path.exists() or path.is_file()), f"{path}：通常のファイルが要る")
            name = (path.parent.resolve() / path.name).relative_to(root).as_posix()
            if not path.exists():
                before[name] = None
            elif path in grown:
                before[name] = {"size": path.stat().st_size}
            else:
                before[name] = {"data": b64encode(path.read_bytes()).decode("ascii"), "mode": path.stat().st_mode & 0o777}
        note = root / UNDO
        write_text(note, json.dumps({"files": before}, ensure_ascii=False))
        _keep(note)
        try:
            yield
            for name in before:
                if (root / name).is_file():
                    _keep(root / name)
        except BaseException:
            recover(root)
            raise
        note.unlink()
