"""手元の資料から、話者つきの台詞集を作る。話者を決められない台詞は、混ぜずに分ける。

読める物：台詞集（JSONL・JSON）、表（CSV・TSV）、字幕（SRT・VTT・ASS）、台本（.zs と、`zenith script read` で読める形）、
「名前「台詞」」「名前：台詞」「【名前】の次の行に台詞」の書き起こし、小説の本文。
"""
from collections import Counter
import csv
import io
import json
from pathlib import Path
import re

from ..base import ZenithError, read_text, require
from ..lang.speakers import attribute
from ..lang.text import Page
from ..script.read import KINDS
from ..script.read import read as convert
from ..script.zs import actor, everything, parse
from ..store.timeline import point

ALIAS = {
    "characterId": "characterid id 人物id",
    "character": "character speaker name who 話者 人物 キャラ キャラクター 役名 名前 発話者",
    "text": "text line dialogue 台詞 セリフ せりふ 本文 発話 内容",
    "work": "work title 作品 作品名",
    "scene": "scene 場面 シーン 章 話 話数",
    "source": "source 出典 出所 ファイル 位置 参照",
    "to": "to target 相手 宛先 聞き手",
    "mood": "mood emotion direction 様子 感情 状況 ト書き",
    "at": "at time 時点 時期",
}
KEY = {word: key for key, words in ALIAS.items() for word in words.split()}
NAME = r"[^\s「」『』（）()\[\]［］【】〔〕{}#＃:：、。，．！？!?…―]{1,16}"
QUOTED = re.compile(rf"[　\s]*({NAME})[　\s]*(?:[（(]([^（）()]*)[）)])?[　\s]*「(.+)」[　\s]*")
COLON = re.compile(rf"[　\s]*({NAME})[　\s]*(?:[（(]([^（）()]*)[）)])?[　\s]*[：:][　\s]*(.+)")
CUE = re.compile(rf"[　\s]*(?:【({NAME})】|〔({NAME})〕|[（(]({NAME})[）)]|[［\[]({NAME})[］\]])[　\s]*(.*)")
JUNK = re.compile(r"［＃[^］]*］|《[^《》]*》|[｜|](?=[^\s]+《)|<[^<>]*>|\{\\[^{}]*\}")
LIMIT = 256 * 1024 * 1024


def decode(path):
    """日本語の資料は、UTF-8 とは限らない。"""
    path = Path(path)
    require(path.is_file(), f"{path}：ファイルが無い")
    data = path.read_bytes()
    require(len(data) <= LIMIT, f"{path}：{LIMIT // 1048576}MB を超えている")
    for name in ("utf-16",) if data[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp932", "euc_jp"):
        try:
            return data.decode(name).replace("\r\n", "\n").replace("\r", "\n")
        except UnicodeDecodeError:
            continue
    raise ZenithError(f"{path}：文字コードが分からない。UTF-8 で保存し直す")


def tidy(value):
    return re.sub(r"[ \t　]*\n[ \t　]*", "", JUNK.sub("", value)).strip()


def said(value):
    """外側のかぎ括弧だけを外す。中の「」は残す。"""
    value = value.strip()
    return value[1:-1] if value[:1] == "「" and value[-1:] == "」" and value.find("」") == len(value) - 1 else value


def table(items):
    """見出しの付いた表や JSON の1件を、台詞集の項目に読み替える。"""
    for n, item in enumerate(items, 1):
        row = {}
        for k, v in item.items() if isinstance(item, dict) else ():
            key = KEY.get(str(k).strip().lower())
            if key and v not in (None, ""):
                row[key] = str(v).strip()
        yield dict(row, text=said(row.get("text", "")), source=row.get("source") or str(n))


def spoken(line, source):
    """話者名の付いた1行。付いていなければ、話者の欄を空けて返す。"""
    m = QUOTED.fullmatch(line) or COLON.fullmatch(line)
    if m:
        return dict(character=m[1], text=said(m[3]), source=source, **({"mood": m[2]} if m[2] else {}))
    m = CUE.fullmatch(line)
    if m and m[5]:
        return dict(character=m[1] or m[2] or m[3] or m[4], text=said(m[5]), source=source)
    return dict(text=said(line), source=source)


def subtitles(raw):
    for n, block in enumerate(re.split(r"\n{2,}", raw), 1):
        lines = [x for x in block.split("\n") if x.strip() and "-->" not in x and not re.fullmatch(r"\d+|WEBVTT.*|NOTE.*", x.strip())]
        if lines:
            yield spoken(tidy("".join(lines)), str(n))


def advanced(raw):
    order = None
    for n, line in enumerate(raw.split("\n"), 1):
        if line.startswith("Format:") and "Text" in line:
            order = [x.strip() for x in line[7:].split(",")]
        elif line.startswith("Dialogue:") and order:
            cell = dict(zip(order, line[9:].split(",", len(order) - 1), strict=False))
            text, who = tidy(re.sub(r"\\[Nnh]", "", cell.get("Text", ""))), cell.get("Name", "").strip()
            if text:
                yield dict(character=who, text=said(text), source=str(n)) if who else spoken(text, str(n))


def transcript(raw):
    """1行に1つの書き起こし。【名前】だけの行は、空行までの話者を決める。地の文は拾わない。"""
    who = None
    for n, line in enumerate(raw.split("\n"), 1):
        line, at = tidy(line), f"{n}行目"
        alone = CUE.fullmatch(line)
        if not line:
            who = None
        elif alone and not alone[5]:
            who = alone[1] or alone[2] or alone[3] or alone[4]
        elif who:
            yield dict(character=who, text=said(line), source=at)
        elif "character" in (row := spoken(line, at)) or line[0] == "「":
            yield row


class Cast:
    """人物の名前だけを持つ、作品の代わり。小説の話者を当てるのに使う。"""
    def __init__(self, names):
        self.people = {who: dict(name=words[0], calls={}) for who, words in names.items()}
        self._names = names

    def names(self, who):
        return self._names[who]


def novel(raw, names):
    require(names, "小説の話者を当てるには、人物の名前が要る。`--name 名前=ID` で渡すか、作品フォルダの中で動かす")
    page = Page(JUNK.sub("", raw))
    for v in attribute(page, Cast(names), list(names)):
        row = dict(text=tidy(v.piece.text), source=f"{page.line(v.piece.start)}行目")
        yield dict(row, characterId=v.who, character=names[v.who][0]) if v.sure else dict(row, hint=v.who or "")


def play(raw, kind, name):
    script = parse(raw if kind == ".zs" else convert(raw, kind, name)[0], name)
    for node, row in everything(script):
        if row["k"] == "say":
            notes = "、".join(str(v) for v in row.get("notes", {}).values())
            yield dict(character=actor(row).strip("?？"), text=tidy(row["text"]), source=str(row.get("id") or node["id"]), scene=str(node.get("place") or node["id"]), **({"mood": notes} if notes else {}))


def loose(raw, names):
    """形の書いていない文章。書き起こしか、小説か。"""
    lines = [x for x in map(tidy, raw.split("\n")) if x]
    marked = sum(bool(QUOTED.fullmatch(x) or COLON.fullmatch(x) or CUE.fullmatch(x)) for x in lines)
    return ("書き起こし", transcript(raw)) if marked >= 3 and marked >= len(lines) * .3 else ("小説", novel(raw, names))


def read(path, names):
    """(形, 台詞) を返す。形は、拡張子と中身から決める。"""
    path, raw = Path(path), decode(path)
    kind = path.suffix.lower()
    if kind in (".jsonl", ".ndjson"):
        items = []
        for line in filter(str.strip, raw.split("\n")):
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError:
                items.append(None)
        return "台詞集", table(items)
    if kind == ".json":
        try:
            doc = json.loads(raw)
        except json.JSONDecodeError as error:
            raise ZenithError(f"{path}：JSON として読めない（{error.lineno}行 {error.colno}字）") from None
        if isinstance(doc, dict):
            doc = next((v for v in doc.values() if isinstance(v, list) and v and isinstance(v[0], dict)), [doc])
        return "台詞集", table(doc)
    if kind in (".csv", ".tsv"):
        return "表", table(csv.DictReader(io.StringIO(raw), delimiter="\t" if kind == ".tsv" else ","))
    if kind in (".srt", ".vtt"):
        return "字幕", subtitles(raw)
    if kind in (".ass", ".ssa"):
        return "字幕", advanced(raw)
    if kind == ".zs" or kind in KINDS:
        return "台本", play(raw, kind, path.stem)
    return loose(raw, names)


def gather(paths, names=None, title="", scene="", at=""):
    """(台詞集の行, 話者が不明な行, 資料ごとの件数)。paths には、(名前, 文章) の組も置ける。names は ID → [呼び名…]。at は、資料に時点が無い行へ付ける時点。"""
    point(at)
    names = {k: list(v) for k, v in (names or {}).items()}
    owner = {n: who for who, words in names.items() for n in (who, *words)}
    rows, unknown, report = [], [], []
    for path in paths:
        raw = path[1] if isinstance(path, tuple) else ""
        given = isinstance(path, tuple)
        path = Path(path[0]) if given else Path(path)
        name = path.name
        kind, found = loose(raw, names) if given else read(path, names)
        count = Counter()
        for r in found:
            text = tidy(r.get("text", ""))
            who = r.get("characterId") or owner.get(r.get("character", "")) or r.get("character")
            count["lines" if text and who else "unknown" if text else "skipped"] += 1
            if not text:
                continue
            base = dict(work=r.get("work") or title or path.stem, scene=r.get("scene") or scene, source=r["source"] if ":" in r["source"] else f"{name}:{r['source']}")
            r["at"] = r.get("at") or at
            if who:
                more = {k: owner.get(r[k], r[k]) if k == "to" else r[k] for k in ("to", "mood", "at") if r.get(k)}
                rows.append(dict(characterId=who, character=r.get("character") or (names.get(who) or [who])[0], **base, text=text, **more))
            else:
                unknown.append(dict(character="", hint=r.get("hint", ""), **base, text=text, at=r["at"]))
        report.append(dict(file=name, kind=kind, **{k: count[k] for k in ("lines", "unknown", "skipped")}))
    return rows, unknown, report


def accepted(work):
    """確定稿から、話者が確かな台詞だけを集める。"""
    from ..script.check import flat, speakers
    from ..script.zs import parse
    out = []
    for key, card in work.cards.items():
        path = work.root / "accepted" / f"{key}.txt"
        if path.is_file():
            voices = flat(parse(read_text(path), key), speakers(work))[2] if work.config["form"] == "game" else attribute(Page(read_text(path)), work, card["cast"])
            cast = card["cast"]
            for v in voices:
                if v.sure:
                    row = dict(characterId=v.who, character=work.people[v.who]["name"], work=work.config["title"], scene=card.get("title") or card.get("place") or key,
                               source=key, text=v.piece.text, at=str(card["at"]))
                    to = [w for w in cast if w != v.who]
                    out.append(dict(row, to=to[0]) if len(to) == 1 else row)
    return out


def ask(unknown):
    """話者を書き足して、もう一度読ませるための表（TSV）。"""
    out = io.StringIO()
    w = csv.writer(out, delimiter="\t", lineterminator="\n")
    w.writerow(["話者", "候補", "作品", "場面", "出所", "時点", "台詞"])
    w.writerows([u["character"], u["hint"], u["work"], u["scene"], u["source"], u["at"], u["text"]] for u in unknown)
    return out.getvalue()


def suggest(unknown, book):
    """話者が不明な行に、話し方の近い人を候補として添える。確かではないので、確定はしない。"""
    guess = book.guess(book.by, least=12)
    for u in unknown if guess else ():
        if not u["hint"] and len(u["text"]) >= 8:
            best = Counter(guess.scores([u])).most_common(2)
            if best[0][1] - best[1][1] >= 2:
                u["hint"] = best[0][0]
    return unknown
