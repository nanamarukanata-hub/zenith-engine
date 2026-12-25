"""速さの検定。10万行の台詞集を読み、1場面ぶんの声の束を作り終えるまでの時間を測る。

    python evals/voice/speed.py [行数]

戯曲の台詞を、人物の名を変えながら必要な行数まで重ねて使う。中身の良し悪しは見ない。
"""
import json
from pathlib import Path
import sys
import tempfile
import time

from run import plays
from zenith_engine.recall.lines import Lines
from zenith_engine.voice.book import Book
from zenith_engine.voice.pack import card, sheet


def main(size=100_000):
    rows = [r for v in plays.corpus("dev").values() for r in v]
    many = []
    while len(many) < size:
        n = len(many) // len(rows)
        many += [dict(r, characterId=f"{r['characterId']}{n % 5}", scene=f"{n}-{r['scene']}") for r in rows]
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "lines.jsonl"
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in many[:size]), encoding="utf-8")
        start = time.perf_counter()
        book = Book(Lines.read(path).rows)
        read = time.perf_counter() - start
        cast = sorted(book.by, key=lambda w: -len(book.by[w]))[:3]
        text = sheet([card(book, w, cast, scene="監査の前夜、時計店で記録を隠した相手を問い詰める", count=8) for w in cast])
        whole = time.perf_counter() - start
    print(f"{size:,}行・{len(book.by)}人。読み込み {read:.2f}秒、3人ぶんの束まで {whole:.2f}秒（束 {len(text):,}字、3人の台詞 {sum(len(book.by[w]) for w in cast):,}行）")
    return whole


if __name__ == "__main__":
    sys.exit(main(*map(int, sys.argv[1:])) > 1)
