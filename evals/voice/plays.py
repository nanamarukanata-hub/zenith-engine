"""声の検定に使う戯曲を、青空文庫から手元に集める。台詞に話者名が付いているので、誰の台詞かの正解が分かる。

    python evals/voice/plays.py 一覧.zip       plays.json の作品を .work/plays/ に置く

著作権の切れた作品だけを使う。本文はリポジトリに入れない（.gitignore の対象）。
"""
from collections import Counter
import io
import json
from pathlib import Path
import re
import sys
import time
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
HOME = HERE.parents[1] / ".work/plays"
NOTE = re.compile(r"［＃[^］]*］|《[^》]*》|[｜※]")
SPOKEN = re.compile(r"^　?(?:（([^（）　]{1,10})）|([^　「」『』、。，．（）…―？！：]{1,10}))(?:　+|(?=（))(.+)$")
SCENE = re.compile(r"^[　\s]*(?:第?[一二三四五六七八九十０-９\d]+[幕場景]|[（(][一二三四五六七八九十０-９\d]+[）)]$|その[一二三四五六七八九十]+$)")
ACT = re.compile(r"[（(][^（）()]*[）)]")


def fetch(rows, home=HOME):
    home.mkdir(parents=True, exist_ok=True)
    for r in rows:
        path = home / f"{r['id']}.txt"
        if not path.exists():
            ask = urllib.request.Request(r["url"], headers={"User-Agent": "zenith-engine-evals"})
            box = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(ask, timeout=30).read()))
            name = next(n for n in box.namelist() if n.lower().endswith(".txt"))
            path.write_text(box.read(name).decode("cp932", errors="replace"), encoding="utf-8")
            time.sleep(1)


def lines(raw, title):
    """本文から、話者つきの台詞を順に取り出す。ト書きは台詞から外し、頭のト書きだけを様子として残す。"""
    body = re.split(r"\n底本[：:]", re.split(r"\n-{20,}\n", raw)[-1])[0]
    found, scene = [], 0
    for line in body.split("\n"):
        line = NOTE.sub("", line).rstrip()
        if SCENE.match(line):
            scene += 1
            continue
        m = SPOKEN.match(line)
        if m:
            said = m[3].strip("　 「」")
            mood = re.match(r"[（(]([^（）()]*)[）)]", said)
            said = ACT.sub("", said).strip("　 「」")
            if said:
                found.append(dict(who=m[1] or m[2], text=said, mood=mood[1] if mood else "", scene=scene))
    often = {w for w, n in Counter(r["who"] for r in found).items() if n >= 8}
    # 行頭の語と全角の空きだけで見分けるので、何度も出ない名は、地の文の書き出しとみなして捨てる。
    kept = [r for r in found if r["who"] in often]
    return [dict(characterId=r["who"], character=r["who"], work=title, scene=f"第{r['scene']}場", source=str(n), text=r["text"], mood=r["mood"]) for n, r in enumerate(kept)]


def listed(split=None):
    return [r for r in json.loads((HERE / "plays.json").read_text(encoding="utf-8")) if split in (None, r["split"])]


def corpus(split=None, home=HOME):
    return {r["title"]: lines((home / f"{r['id']}.txt").read_text(encoding="utf-8"), r["title"]) for r in listed(split) if (home / f"{r['id']}.txt").exists()}


if __name__ == "__main__":
    fetch(listed())
    print({k: len(v) for k, v in corpus().items()})
    sys.exit(0)
