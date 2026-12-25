"""文体の警告が、人の文章と AI の稿の、どちらでよく鳴るか。

    python3 evals/craft/style.py [AIの稿のフォルダ …]

人の文章は、公有の調整用の連載（.work/serials、serials.py が取ってくる）。両方で同じように鳴る規則は、
AI の癖を見つけていない。人のほうでよく鳴る規則は、良い文章を崩させる。どちらも、残す理由が無い。
"""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "skills/zenith-engine/scripts"), str(Path(__file__).parent)]
import serials  # noqa: E402
from zenith_engine.check import style  # noqa: E402
from zenith_engine.lang.text import Page  # noqa: E402

SIZE, SHORT, LIMIT = 2000, 600, 1.0     # 1場面の字数／短すぎて数えない切れ端／人の場面で鳴ってよい割合（%）
TASTE = ("told_feeling", "moral_close", "one_line_paragraphs")   # 表記でない規則


def scenes(body):
    out, now = [], ""
    for line in body.split("\n"):
        now += line + "\n"
        if len(now) >= SIZE:
            out, now = [*out, now], ""
    return out + [now] * (len(now) > SHORT)


def rate(parts):
    """→ {規則: 鳴った場面の割合（%）}"""
    hits = [{f["rule"] for f in style.check(Page(p))} for p in parts]
    return {rule: round(100 * sum(rule in h for h in hits) / len(parts), 1) for rule in TASTE} if parts else {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folders", nargs="*", type=Path)
    human = [s for w in serials.works("dev") for e in serials.episodes(w) for s in scenes(e)]
    ours = [p.read_text(encoding="utf-8") for f in ap.parse_args().folders for p in sorted(f.rglob("*.txt"))]
    ours = [t for t in ours if not any(line.startswith("== ") for line in t.splitlines())]
    a, b = rate(human), rate(ours)
    print(f"人 {len(human)}場面、{sum(map(len, human)):,}字" + (f"／AI {len(ours)}稿" if ours else ""))
    for rule in TASTE:
        print(f"   {rule:22}人 {a[rule]:4}%" + (f"  AI {b[rule]:4}%" if ours else ""))
    return int(max(a.values()) > LIMIT)


if __name__ == "__main__":
    raise SystemExit(main())
