"""`zenith script` の中身。作品の全場面か、渡された .zs を1本の台本として扱う。"""
from pathlib import Path

from ..base import ZenithError, read_text, require, write_text
from ..check.rules import make
from . import lang, out
from .check import BOX, check as inspect, merge, metrics, scenes, targets
from .read import KINDS, read
from .zs import actor, everything, parse, speaking, stamp

FORMS = {"md": ".md", "csv": ".csv", "xliff": ".xlf", "yarn": ".yarn", "ink": ".ink", "ks": ".ks", "play": ".html", "json": ".json"}
MAKE = dict(yarn=out.yarn, ink=out.ink, ks=out.tyrano, play=out.play, json=out.dump)


def gather(work, files):
    """→ [(カードか None, 台本, 元のファイル)]。ファイルを省くと、作品の全場面と script/ の .zs。"""
    if files:
        return [(None, parse(read_text(f), Path(f).name), Path(f)) for f in files]
    require(work, "作品フォルダの外では、.zs のファイルを渡す")
    parts = [(card, s, None) for card, s in scenes(work)] if work.config["form"] == "game" else []
    parts += [(None, parse(read_text(p), p.name), p) for p in sorted((work.root / "script").glob("*.zs"))]
    require(parts, "台本が無い。場面の稿か、script/ の .zs が要る")
    return parts


def base_of(work, files):
    """訳と書き出しを置く所。"""
    return work.root / "script" if work and not files else Path(files[0]).resolve().parent


def one(work, parts):
    whole, clash = merge([(c["id"] if c else None, s) for c, s, _ in parts])
    require(not clash, "台本を1本につなげない：" + "／".join(clash))
    whole["title"] = whole["title"] or (work.config["title"] if work else "台本")
    boxes = {s["box"] for _, s, _ in parts if s.get("box")}
    whole["box"] = min(boxes) if boxes else (work.config.get("box") if work else None) or BOX
    return whole


def check(work, files):
    parts = gather(work, files)
    found, tour, whole = inspect([(c, s) for c, s, _ in parts], work, None, targets(work) if work else ())
    seen = {}
    for _, r in everything(whole):
        if speaking(r) and "id" in r:
            seen.setdefault(r["id"], []).append(r)
    found += [make("duplicate_id", r["at"], r["text"][:40], k, row=r) for k, rows in seen.items() if len(rows) > 1 for r in rows[1:]
              if not any(f["rule"] == "duplicate_id" and f.get("row") is r for f in found)]
    order = {"error": 0, "warn": 1}
    show = [dict(scene=f.get("scene"), line=(f.get("row") or {}).get("line"), rule=f["rule"], what=f["title"], quote=f["quote"], detail=f["detail"], fix=f["fix"], severity=f["severity"])
            for f in sorted(found, key=lambda f: (order.get(f["severity"], 2), str(f.get("scene")), f["at"] or 0))]
    pick = lambda s: [{k: v for k, v in f.items() if k != "severity" and v not in (None, "")} for f in show if f["severity"] == s]  # noqa: E731
    return dict(errors=pick("error"), warnings=pick("warn"), metrics=metrics(tour, whole))


def ids(work, files):
    """ID の無い行へ ID を振る。ファイルをまたいで同じ ID があれば、後のほうを付け直す。"""
    parts, taken, done = gather(work, files), set(), {}
    for _, script, path in parts:
        if path:
            body, added = stamp(read_text(path), taken, path.name)
            if added:
                write_text(path, body)
            done[path.name], script = added, parse(body, path.name)
        taken |= {r["id"] for _, r in everything(script) if speaking(r) and "id" in r}
    return dict(added=done, total=len(taken))


def emit(work, files, form, who=None, language=None, target=None):
    parts = gather(work, files)
    whole, folder = one(work, parts), base_of(work, files)
    lost = [r["text"][:20] for _, r in everything(whole) if speaking(r) and "id" not in r]
    require(not lost or form == "play", f"ID の無い行が{len(lost)}行ある（{lost[0] if lost else ''}…）。先に `zenith script ids` で振る")
    people = {actor(r) for _, r in everything(whole) if r["k"] == "say"}
    require(who is None or who in people, f"話者 {who} の台詞が無い。いるのは " + "、".join(sorted(people)))
    note = {}
    if form == "xliff":
        require(language, "訳の書き出しには --lang が要る")
        have = lang.words(folder, language)
        note = {k: v if k == "stale" else len(v) for k, v in lang.state(whole, have).items() if k in ("missing", "stale")}
        body = out.xliff(whole, language, have, box=whole["box"])
    else:
        if language:
            have = lang.words(folder, language)
            require(have, f"{language} の訳がまだ無い。`zenith script out --as xliff --lang {language}` で書き出して訳し、`zenith script lang` で取り込む")
            note = {k: v if k == "stale" else len(v) for k, v in lang.state(whole, have).items() if k in ("missing", "stale")}
            whole = out.swap(whole, have)
        if form in ("md", "csv"):
            body = out.sheet(whole, who) if form == "md" else out.recording(whole, who)
        else:
            body = MAKE[form](whole)
    stem = (parts[0][2].stem if files else "script") + (f".{who}" if who else "") + (f".{language}" if language else "")
    path = Path(target) if target else (folder if files else work.root / "out") / (stem + FORMS[form])
    write_text(path, body)
    return dict(file=str(path), **note)


def bring(work, files, target=None):
    """ほかの形の台本を .zs にする。"""
    require(files, "読むファイルを渡す（" + "・".join(KINDS) + "）")
    require(not target or len(files) == 1, "--out は、ファイルを1つだけ読む時に使う")
    taken = {r["id"] for _, s, _ in gather(work, []) for _, r in everything(s) if "id" in r} if work and _has(work) else set()
    done, left = [], []
    for f in map(Path, files):
        body, missed = read(read_text(f), f.suffix.lower(), f.stem, taken)
        path = Path(target) if target else (work.root / "script" if work else f.parent) / (f.stem + ".zs")
        require(not path.exists(), f"{path} がもうある。--out で別の名を付ける")
        write_text(path, body)
        done.append(str(path))
        taken |= {r["id"] for _, r in everything(parse(body)) if "id" in r}
        left += [f"{f.name} {m}" for m in missed]
    return dict(files=done, unread=left, next="unread の行は、台本の中に「未変換」の覚え書きとして残してある" if left else "`zenith script check` で分岐を確かめる")


def _has(work):
    try:
        return bool(gather(work, []))
    except ZenithError:
        return False


def translate(work, files):
    """XLIFF を渡せば取り込む。渡さなければ、言語ごとの進み具合を返す。"""
    given = [f for f in files if Path(f).suffix.lower() in (".xlf", ".xliff")]
    sources = [f for f in files if f not in given]
    folder, whole = base_of(work, sources) if work or sources else None, None
    require(folder, "作品フォルダの外では、.zs と .xlf を一緒に渡す")
    whole = one(work, gather(work, sources))
    if given:
        return dict(done=[lang.bring(folder, f, whole) for f in given])
    return dict(languages=[dict(lang=x, **{k: v if k in ("stale", "done") else len(v) for k, v in lang.state(whole, lang.words(folder, x)).items()}) for x in lang.languages(folder)])
