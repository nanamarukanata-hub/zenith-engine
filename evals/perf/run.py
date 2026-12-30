"""辞書と設定検索の再現可能なマイクロベンチ（Python標準ライブラリのみ）。"""
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time
import tracemalloc

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills/zenith-engine/scripts"))
from zenith_engine.lang.lexicon import Lexicon  # noqa: E402
from zenith_engine.recall.index import Index  # noqa: E402


def main():
    docs = {f"f{i}": f"港の倉庫番号{i}で朝倉は鍵を保管した。識別子 code{i}" for i in range(20000)}
    queries = ["鍵 港", "倉庫番号156", "code100", "不存在", "朝倉", "鍵 港"] * 15
    start = time.perf_counter()
    for _ in range(200):
        Lexicon([{"w": "鳥", "same": ["ハシビロコウ"]}])
    lex = time.perf_counter() - start
    tracemalloc.start()
    idx = Index(docs)
    retained, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    runs = []
    for _ in range(3):
        start = time.perf_counter()
        results = [idx.search(q, 10, {"f1": 2}) for q in queries]
        runs.append(time.perf_counter() - start)
    print(json.dumps(dict(
        lexicon_seconds=lex, index_search_median=statistics.median(runs),
        index_retained_bytes=retained, index_peak_bytes=peak,
        results_sha256=hashlib.sha256(json.dumps(results, ensure_ascii=False).encode("utf-8")).hexdigest(),
    ), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
