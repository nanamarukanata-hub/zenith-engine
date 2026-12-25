#!/usr/bin/env python3
"""スキルのフォルダから、導入なしで ZENITH Engine を動かす。"""
from pathlib import Path
import sys

if sys.version_info < (3, 10):
    raise SystemExit("zenith: Python 3.10 以上が要る")
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from zenith_engine.__main__ import run  # noqa: E402

if __name__ == "__main__":
    run()
