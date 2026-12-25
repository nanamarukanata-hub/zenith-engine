"""確定した場面を、読む順に章へ組む。"""
from dataclasses import dataclass, field

from ..base import read_text, require
from ..store.commit import tampered
from ..store.timeline import place, tag

DIGITS = "〇一二三四五六七八九"


def kanji(n):
    """章の番号に使う漢数字。"""
    if n < 10:
        return DIGITS[n]
    if n < 100:
        ten, one = divmod(n, 10)
        return ("" if ten == 1 else DIGITS[ten]) + "十" + (DIGITS[one] if one else "")
    return "".join(DIGITS[int(d)] for d in str(n))


@dataclass
class Chapter:
    number: int
    title: str
    scenes: list = field(default_factory=list)   # [(場面ID, 本文)]


def build(work, branch=None):
    """(章の一覧, まだ確定していない場面)。確定稿だけを使い、書き換えられた稿があれば止まる。"""
    require(work.config["form"] == "novel", "本にできるのは小説の作品。台本は `zenith script out` で書き出す")
    live = {r["id"]: r for r in work.journal.live(work.lineage(branch)) if r["op"] == "accept"}
    require(live, "確定した場面が無い。`zenith accept` の後で使う")
    changed = tampered(work)
    require(not changed, f"確定した後に書き換えられた稿がある：{'・'.join(changed)}。直した稿は `zenith accept` を通す")
    names, chapters = work.config.get("chapters", {}), {}
    for row in sorted(live.values(), key=lambda r: (place(r["at"]), r["n"])):
        number = place(row["at"])[0]
        chapters.setdefault(number, Chapter(number, "")).scenes.append((row["id"], row.get("title"), read_text(work.root / row["draft"]["file"]).strip("\n")))
    for number, chapter in chapters.items():
        titles = [t for _, t, _ in chapter.scenes if t]
        # 1章1場面なら、場面の題がそのまま章の題になる。
        name = names.get(str(number)) or (titles[0] if len(chapter.scenes) == 1 and titles else "")
        chapter.title = f"第{kanji(number)}章　{name}".rstrip("　")
        chapter.scenes = [(key, body) for key, _, body in chapter.scenes]
    waiting = [f"{c['id']}（{tag(c['at'])}）" for c in work.cards.values() if c["id"] not in live]
    return list(chapters.values()), waiting


def plain(work, chapters):
    """組版や校正へ渡す、1本の本文。ルビは｜《》、傍点は《《》》のまま残す。"""
    out = [work.config["title"], work.config.get("author", ""), ""]
    for chapter in chapters:
        out += ["", chapter.title, "", "\n\n　　　＊\n\n".join(body for _, body in chapter.scenes), ""]
    return "\n".join(out).rstrip("\n") + "\n"
