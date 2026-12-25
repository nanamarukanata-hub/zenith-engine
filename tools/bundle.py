"""エンジンの写しを、別の配布物の中へ置く。写しは手で直さず、毎回ここから作り直す。

    python tools/bundle.py 置く場所/zenith_engine           作り直す
    python tools/bundle.py 置く場所/zenith_engine --check   本体と同じかを確かめる（違えば終了コード1）
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys

SOURCE = Path(__file__).resolve().parents[1] / "src/zenith_engine"
MARK = "BUNDLE.json"


def contents(folder):
    """改行の違いで、同じ中身が別物に見えないようにする。"""
    return {p.relative_to(folder).as_posix(): p.read_bytes().replace(b"\r\n", b"\n") for p in sorted(folder.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts and p.name != MARK}


def fingerprint(files):
    total = sha256()
    for name, data in sorted(files.items()):
        total.update(f"{name}\0{sha256(data).hexdigest()}\n".encode())
    return total.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--check", action="store_true")
    a = parser.parse_args()
    files = contents(SOURCE)
    if a.check:
        there = contents(a.target)
        gaps = sorted(k for k in files.keys() | there.keys() if files.get(k) != there.get(k))
        print("\n".join(gaps) or "同じ")
        return int(bool(gaps))
    if a.target.exists():
        # 写しでない場所を、消してしまわないため。
        if not (a.target / MARK).is_file():
            sys.exit(f"{a.target} は写しではない（{MARK} が無い）")
        shutil.rmtree(a.target)
    for name, data in files.items():
        path = a.target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    version = next(line.split('"')[1] for line in files["__init__.py"].decode().splitlines() if line.startswith("__version__"))
    note = dict(note="ZENITH Engine の写し。ここでは直さず、zenith-engine の tools/bundle.py で作り直す", source="https://github.com/nanamarukanata-hub/zenith-engine", version=version, files=len(files), sha256=fingerprint(files))
    (a.target / MARK).write_text(json.dumps(note, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{a.target}：{version}、{len(files)}ファイル")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
