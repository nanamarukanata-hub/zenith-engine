"""誰が何を書いたかの記録。出稿の時に、AI の利用区分と素材の許諾をここから数える。"""
from datetime import date
from difflib import SequenceMatcher
import json
import re

from ..base import digest, parse_json, read_text, require, shape
from .transaction import exclusive

KINDS = ("text", "material", "design", "translation")
BY = ("ai", "human", "both")


def pieces(value):
    return [s for s in re.split(r"(?<=[。！？!?\n」])", value) if s.strip()]


def share(source, final):
    """final のうち、source からそのまま残っている字の割合。"""
    a, b = pieces(source), pieces(final)
    total = sum(map(len, b)) or 1
    kept = 0
    for op, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            kept += sum(map(len, b[j1:j2]))
        elif op == "replace":
            x, y = "".join(a[i1:i2]), "".join(b[j1:j2])
            if len(x) * len(y) <= 4_000_000:
                # 語の断片の偶然の一致を、書き手の貢献に数えない。
                kept += sum(m.size for m in SequenceMatcher(None, x, y, autojunk=False).get_matching_blocks() if m.size >= 4)
    return round(min(1.0, kept / total), 3)


def path(work):
    return work.root / "rights.jsonl"


def entries(work):
    target = path(work)
    out = []
    for n, line in enumerate(read_text(target).split("\n") if target.is_file() else [], 1):
        if line.strip():
            row = parse_json(line, f"rights.jsonl {n}行目")
            require(isinstance(row, dict) and row.get("kind") in KINDS, f"rights.jsonl {n}行目：kind は {'・'.join(KINDS)}")
            out.append(row)
    return out


def add(work, row):
    shape(row, "kind", "scene sha256 chars by ai_share tool name origin license holder proof note on asset", "rights")
    require(row["kind"] in KINDS, f"rights：kind は {'・'.join(KINDS)}")
    row = {"on": date.today().isoformat(), **row}
    with exclusive(work.root), path(work).open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    return row


def record(work, scene, final, by, source=None):
    require(by in BY, "by は ai・human・both")
    ai = 1.0 if by == "ai" else 0.0 if source is None else share(source, final)
    if by == "both" and source is None:
        ai = None
    return add(work, dict(kind="text", scene=scene, sha256=digest(final)[:16], chars=len(final.strip()), by=by, ai_share=ai))


def cleared_names(work):
    return {name for r in entries(work) if r["kind"] != "text" and r.get("license") and (r.get("proof") or r.get("by") == "human")
            for name in (r.get("name"), r.get("asset"), r.get("origin")) if name}


def closed(work, titles):
    """商用の作品で、台詞を見本に使えない作品名。許諾の記録があれば使える。数えた特徴は、記録が無くても使う。"""
    return {t for t in titles if t != work.config["title"]} - cleared_names(work) if work.config.get("commercial") else set()


def missing(work, assets=()):
    """許諾の記録が足りない素材。商用の作品は、これが空になるまで外へ出さない。"""
    held = [r for r in entries(work) if r["kind"] != "text"]
    cleared = cleared_names(work)
    out = []

    def lack(name, what):
        if name not in cleared:
            out.append(dict(name=name, what=what, fix=f"zenith rights add --name {name} --license 許諾の種類 --holder 権利者 --proof 契約書や利用規約の場所"))
    if work.config.get("derivative"):
        lack("原作", "二次創作の作品。原作の権利者の許諾が要る")
    for key, row in work.sources.items():
        if row["kind"] != "approved" and not row.get("license"):
            lack(key, f"出典「{row['origin']}」に license の記録が無い")
    for r in held:
        name = r.get("name") or r.get("asset") or r.get("origin") or r["kind"]
        if not r.get("license") or not (r.get("proof") or r.get("by") == "human"):
            lack(name, "許諾の種類か、証拠の場所が書かれていない")
    for path in assets:
        lack(path.name, "表紙などの画像に、作った人と許諾の記録が無い")
    return [r for n, r in enumerate(out) if r["name"] not in {x["name"] for x in out[:n]}]


def summary(work):
    """確定稿について、誰がどれだけ書いたか。最後の確定だけを数える。"""
    last = {r["scene"]: r for r in entries(work) if r["kind"] == "text"}
    live = {r["id"] for r in work.journal.live(work.lineage()) if r["op"] == "accept"}
    rows = [r for k, r in last.items() if k in live]
    chars = sum(r["chars"] for r in rows)
    known = [r for r in rows if r.get("ai_share") is not None]
    return dict(場面=len(rows), 字数=chars, AIの文がそのまま残る割合=round(sum(r["chars"] * r["ai_share"] for r in known) / (sum(r["chars"] for r in known) or 1), 3) if known else None,
                割合が分からない場面=[r["scene"] for r in rows if r.get("ai_share") is None], 素材=[r for r in entries(work) if r["kind"] != "text"])
