"""本人に読んでもらう用紙を作る（開発用。呼ばない）。

    python3 evals/duel/paper.py 出力フォルダ 課題 課題 …
"""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "skills/zenith-engine/scripts"))
from zenith_engine.judge import ballot  # noqa: E402

ARMS = ("engine", "plain", "old")
NOTE = "どれもラノベの1話の、最初の場面です。前の話は要りません。"


def plain(source):
    """段落ごとに空行を挟む稿と挟まない稿があるので、そろえる。言葉は変えない。"""
    rows = source.strip("\n").split("\n")
    blank = sum(not r.strip() for r in rows)
    return "\n".join(r for r in rows if r.strip()) + "\n" if blank * 3 > len(rows) else source


def main(folder, *names):
    folder = Path(folder)
    (folder / "稿").mkdir(parents=True, exist_ok=True)
    sets = []
    for name in names:
        sets.append([])
        for source in (HERE / "drafts" / f"{name}.{arm}.txt" for arm in ARMS):
            if source.exists():
                target = folder / "稿" / source.name
                target.write_text(plain(source.read_text(encoding="utf-8")), encoding="utf-8")
                sets[-1].append(target)
    print(json.dumps(ballot.make(folder, sets, "ラノベ読みくらべ", NOTE), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
