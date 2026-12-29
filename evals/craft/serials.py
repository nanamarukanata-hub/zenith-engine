"""公有の連載作品を、話ごとに分けて渡す。本文は初回だけ青空文庫から .work/serials/ へ取り、リポジトリには置かない。"""
import json
from pathlib import Path
import re
import time
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
KEPT = HERE.parents[1] / ".work/serials"
HEAD = re.compile(r"^.*(?:［＃「[^」]*」は(?:大|中|小)見出し］|［＃(?:ここで)?(?:大|中|小)見出し終わり］).*$|^　{3,}[０-９]+$", re.M)
NOTE = re.compile(r"［＃[^］]*］|《[^》]*》|[｜※]")


def fetch(url, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    box = path.with_suffix(".zip")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "zenith-engine-evals"}), timeout=60) as stream:
        box.write_bytes(stream.read())
    with zipfile.ZipFile(box) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".txt"))
        path.write_text(z.read(name).decode("cp932", errors="replace").replace("\r\n", "\n"), encoding="utf-8")
    box.unlink()
    time.sleep(0.4)


def text(work, n):
    path = KEPT / f"{work['id']}-{n:02d}.txt"
    if not path.is_file():
        fetch(work["urls"][n], path)
    raw = path.read_text(encoding="utf-8")
    return re.split(r"\n底本[：:]", re.split(r"\n-{20,}\n", raw)[-1])[0]


def clean(body):
    body = re.sub(r"\n{3,}", "\n\n", NOTE.sub("", body)).strip("\n") + "\n"
    # 手紙の章は、段落の頭に開いたままの「が付く。台詞ではないので外す。
    return re.sub(r"^　*「(?=[^」\n]*$)", "　", body, flags=re.M) if body.lstrip("　").startswith("「") and body.count("「") > body.count("」") else body


def episodes(work, least=300):
    """話の並び。見出しで切った節を1話とする。短編の連作は、編をまたいで並べる。"""
    parts = [p for n in range(len(work["urls"])) for p in HEAD.split(text(work, n))]
    return [c for c in map(clean, parts) if len(c) >= least]


def works(split=None):
    return [w for w in json.loads((HERE / "serials.json").read_text(encoding="utf-8")) if split in (None, w["split"])]


if __name__ == "__main__":
    for w in works():
        cut = episodes(w)
        size = sorted(map(len, cut))
        print(f"{w['split']}　{w['title']}（{w['author']}）　{len(cut)}{w['unit']}　{sum(size)}字　中央値 {size[len(size) // 2]}字　最短 {size[0]}")
