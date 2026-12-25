"""作品知識の照合を測る。仕込んだ傷をいくつ見つけるかと、正しい稿で何回鳴るか。

    python evals/lore/run.py            仕込んだ傷（調整用42・確認用21）と、公有の小説3作の自然な本文
    python evals/lore/run.py --reveal   確認用の中身も出す（検査を直し終えてから使う）

小説の本文は、初回だけ青空文庫から .work/ へ取る。確認用は件数だけを出し、中身を見て検査を直さない。
"""
import json
from pathlib import Path
import re
import sys
import time
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "skills/zenith-engine/scripts"))
from zenith_engine.lang.lexicon import Lexicon  # noqa: E402
from zenith_engine.lang.speakers import attribute  # noqa: E402
from zenith_engine.lang.text import Page  # noqa: E402
from zenith_engine.lore.audit import clashes  # noqa: E402
from zenith_engine.lore.book import Lore  # noqa: E402
from zenith_engine.lore.gather import gather  # noqa: E402
from zenith_engine.lore.match import Match  # noqa: E402
from zenith_engine.voice.gather import Cast  # noqa: E402

DOC = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
LEXICON = Lexicon()


def pack(key):
    p = DOC["packs"][key]
    rows, left, _ = gather([HERE / key / n for n in p["files"] if not n.endswith("post.json")], p["title"])
    more = [HERE / key / n for n in p["files"] if n.endswith("post.json")]
    if more:
        extra, less, _ = gather(more)
        rows, left = rows + extra, left + less
    assert not left, left
    return rows


def check(rows, body, cast, pov, clocks):
    lore = Lore(rows, clocks)
    page = Page(body)
    who = {w: lore.person(w) for w in [*cast, pov]}
    crew = Cast({w: lore.names[w] for w in who.values()})
    for r in lore.get("call"):
        if r.who in crew.people:
            crew.people[r.who]["calls"][r.to] = r.say
    voices = attribute(page, crew, list(dict.fromkeys(who[w] for w in cast)))
    return Match(lore, page, voices, [who[w] for w in cast], who[pov], LEXICON).run()


def planted():
    packs, out = {k: pack(k) for k in DOC["packs"]}, []
    base = {}
    for key, d in DOC["drafts"].items():
        body = (HERE / f"drafts/{key}.txt").read_text(encoding="utf-8")
        found = check(packs[d["pack"]], body, d["cast"], d["pov"], d["clocks"])
        base[key] = {(f[0], f[5]) for f in found}
        out.append(dict(id=key, split=DOC["packs"][d["pack"]]["split"], kind="clean", found=found, sentences=len(Page(body).sentences)))
    quiet = {k: len(clashes(Lore(rows), LEXICON)) for k, rows in packs.items()}
    for c in DOC["cases"]:
        if "rows" in c:
            rows = packs[c["pack"]]
            found = clashes(Lore([*rows, *({"id": f"added-{n}", **r, "class": "official"} for n, r in enumerate(c["rows"]))]), LEXICON)
            out.append(dict(id=c["id"], split=DOC["packs"][c["pack"]]["split"], kind="clash", hit=any("added-" in x for f in found for x in f[2:]), extra=[], found=found))
            continue
        d = DOC["drafts"][c["draft"]]
        body = (HERE / f"drafts/{c['draft']}.txt").read_text(encoding="utf-8")
        for old, new in c["edits"]:
            body = body.replace(old, new)
        found = check(packs[d["pack"]], body, d["cast"], d["pov"], d["clocks"])
        fresh = [f for f in found if (f[0], f[5]) not in base[c["draft"]]]
        out.append(dict(id=c["id"], split=DOC["packs"][d["pack"]]["split"], kind=c["kind"], hit=any(f[0] == "lore_" + c["kind"] for f in fresh),
                        extra=[f for f in fresh if f[0] != "lore_" + c["kind"]], found=found))
    return out, quiet


def chapters(novel):
    path = ROOT / ".work/novels" / f"{novel['id']}.txt"
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        box = path.with_suffix(".zip")
        with urllib.request.urlopen(urllib.request.Request(novel["url"], headers={"User-Agent": "zenith-engine-evals"}), timeout=60) as stream:
            box.write_bytes(stream.read())
        with zipfile.ZipFile(box) as z:
            path.write_text(z.read(next(n for n in z.namelist() if n.lower().endswith(".txt"))).decode("cp932", errors="replace").replace("\r\n", "\n"), encoding="utf-8")
    raw = path.read_text(encoding="utf-8")
    body = re.split(r"\n底本[：:]", re.split(r"\n-{20,}\n", raw)[-1])[0]
    return [re.sub(r"［＃[^］]*］|《[^》]*》|[｜※]", "", c) for c in re.split(r"^.*［＃「[^」]*」は中見出し］.*$", body, flags=re.M)[1:]]


def natural(novel):
    """自然な本文で測る。時計を1章早めた時に、その章の出来事に気づくか。正しい時計の時に、先の章の出来事が鳴らないか。"""
    title, cut = novel["title"], chapters(novel)
    rows = [dict(id=f"p{n}", kind="person", work=title, who=who, aka=[w for w in words if w != who]) for n, (who, words) in enumerate(novel["people"].items())]
    rows += [dict(id=f"e{n}", kind="event", work=title, text=text, at=f"第{at}章", **{"class": "official"}) for n, (at, text) in enumerate(novel["events"])]
    seen, false, pairs, lines, loud = set(), [], 0, 0, []
    for n, body in enumerate(cut, 1):
        cast = [w for w, words in novel["people"].items() if any(x in body for x in words)]
        early = {f[5] for f in check(rows, body, cast, novel["pov"], {title: max(0, n - 1)}) if f[0] == "lore_early"}
        seen |= {k for k in early if novel["events"][int(k[1:])][0] == n}
        now = check(rows, body, cast, novel["pov"], {title: n})
        false += [(n, f) for f in now]
        pairs += sum(at > n for at, _ in novel["events"])
        lines += len(Page(body).sentences)
        loud += [novel["events"][int(k[1:])][1] for k in early if novel["events"][int(k[1:])][0] == n]
    return dict(caught=len(seen), of=len(novel["events"]), false=len(false), pairs=pairs, sentences=lines, missed=[e for i, e in enumerate(novel["events"]) if f"e{i}" not in seen], alarms=false)


if __name__ == "__main__":
    start, reveal = time.perf_counter(), "--reveal" in sys.argv
    rows, quiet = planted()
    kinds = ["call", "early", "unaware", "locked", "unsure", "never", "clash"]
    for split in ("dev", "holdout"):
        mine = [r for r in rows if r["split"] == split]
        bad = [r for r in mine if r["kind"] != "clean"]
        clean = [r for r in mine if r["kind"] == "clean"]
        by = "　".join(f"{k} {sum(r['hit'] for r in bad if r['kind'] == k)}/{sum(r['kind'] == k for r in bad)}" for k in kinds)
        lines = sum(r["sentences"] for r in clean)
        print(f"{split}：検出 {sum(r['hit'] for r in bad)}/{len(bad)}　正しい稿で {sum(len(r['found']) for r in clean)}回／{lines}文　傷と無関係な指摘 {sum(len(r['extra']) for r in bad)}　（{by}）")
        if split == "dev" or reveal:
            for r in mine:
                if r["kind"] == "clean" and r["found"] or r["kind"] != "clean" and (not r["hit"] or r["extra"]):
                    print("  誤報" if r["kind"] == "clean" else "  見逃し" if not r["hit"] else "  余分", r["id"], [(f[0], f[-2] if len(f) > 4 else f[1]) for f in (r["found"] if r["kind"] == "clean" else r["extra"])])
    print("資料だけの点検で、傷の無い時に鳴る数", quiet)
    if "--planted" not in sys.argv:
        for novel in json.loads((HERE / "novels.json").read_text(encoding="utf-8"))["novels"]:
            r = natural(novel)
            print(f"{novel['title']}（{novel['split']}）：時計を1章早めた時に気づいた出来事 {r['caught']}/{r['of']}　正しい時計で鳴った {r['false']}回／（先の出来事×章）{r['pairs']}組・{r['sentences']}文")
            if novel["split"] == "dev" or reveal:
                for at, text in r["missed"]:
                    print("  見逃し", at, text)
                for n, f in r["alarms"]:
                    print("  誤報", n, f[0], f[4][:60], "←", f[3][:50])
    print("所要", round(time.perf_counter() - start, 1), "秒")
