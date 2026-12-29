"""単一書き手での例外時の復元。電源断や並行書込への耐性は別途必要。"""
from contextlib import contextmanager
import os
from pathlib import Path
import tempfile

from ..base import require


@contextmanager
def rollback_files(paths):
    """変更前のバイト列とモードを保存し、例外時に復元する。"""
    before = {}
    for path in dict.fromkeys(map(Path, paths)):
        require(not path.is_symlink() and (not path.exists() or path.is_file()), f"{path}：通常のファイルが要る")
        before[path] = (path.read_bytes(), path.stat().st_mode & 0o777) if path.exists() else None
    try:
        yield
    except BaseException:
        for path, prior in reversed(list(before.items())):
            if prior is None:
                path.unlink(missing_ok=True)
                continue
            data, mode = prior
            if path.is_file() and path.read_bytes() == data and path.stat().st_mode & 0o777 == mode:
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, name = tempfile.mkstemp(dir=path.parent, prefix=".zenith-rollback-")
            try:
                with os.fdopen(fd, "wb") as stream:
                    stream.write(data)
                os.chmod(name, mode)
                os.replace(name, path)
            finally:
                Path(name).unlink(missing_ok=True)
        raise
