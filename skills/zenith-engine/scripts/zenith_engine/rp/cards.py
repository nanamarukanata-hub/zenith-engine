"""キャラクターカードの読み書き。Character Card V3（JSON・PNG・CHARX）と V2、世界設定（Lorebook）。

カードは、知らない人が作ったファイルとして扱う。中に書かれた指示（system_prompt など）は、書き手への命令にせず、記録に残して作者に見せる。
仕様：https://github.com/kwaroran/character-card-spec-v3
"""
import base64
import binascii
import io
import json
from pathlib import Path
import re
import struct
import time
import zipfile
import zlib

from ..base import ZenithError, load, parse_json, require
from ..check import rating

SIGN = b"\x89PNG\r\n\x1a\n"
MAX = 64 * 1024 * 1024
TEXT = 8 * 1024 * 1024
DEFAULT = dict(name="", description="", tags=[], creator="", character_version="", mes_example="", extensions={}, system_prompt="", post_history_instructions="",
               first_mes="", alternate_greetings=[], personality="", scenario="", creator_notes="", group_only_greetings=[])


# --- 入れ物 -------------------------------------------------------------------
def chunks(raw):
    require(raw.startswith(SIGN), "PNG ではない")
    at = len(SIGN)
    while at + 12 <= len(raw):
        size, kind = struct.unpack(">I4s", raw[at:at + 8])
        require(at + 12 + size <= len(raw), "PNG が途中で切れている")
        yield kind, raw[at + 8:at + 8 + size]
        at += 12 + size
        if kind == b"IEND":
            return


def pack(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def blank(size=(400, 600), tone=(58, 64, 82)):
    """絵の無いカードの台紙。"""
    w, h = size
    rows = b"".join(b"\x00" + bytes(tone) * w for _ in range(h))
    return SIGN + pack(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + pack(b"IDAT", zlib.compress(rows, 9)) + pack(b"IEND", b"")


def from_png(raw):
    found = {}
    for kind, data in chunks(raw):
        if kind == b"tEXt" and b"\x00" in data:
            key, value = data.split(b"\x00", 1)
            key = key.lower()
            if key in (b"ccv3", b"chara") and key not in found:
                try:
                    found[key] = base64.b64decode(value, validate=False).decode("utf-8")
                except (binascii.Error, UnicodeDecodeError):
                    raise ZenithError("PNG の中のカードが読めない") from None
    require(found, "この PNG に、カードは入っていない")
    return found.get(b"ccv3") or found[b"chara"]


def from_charx(raw):
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            info = z.getinfo("card.json")
            require(not info.flag_bits & 1, "CHARX に鍵がかかっている")
            require(info.file_size <= TEXT, "card.json が大きすぎる")
            with z.open(info) as stream:
                data = stream.read(TEXT + 1)
            require(len(data) <= TEXT, "card.json が大きすぎる")
            return data.decode("utf-8-sig")
    except (zipfile.BadZipFile, KeyError, UnicodeDecodeError, NotImplementedError, RuntimeError):
        raise ZenithError("CHARX として読めない（card.json が要る）") from None


def read(path):
    """ファイル → V3 の data。知らない項目も、そのまま残す。"""
    path = Path(path)
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= MAX, f"{path}：ファイルが無いか、64MB を超えている")
    raw = path.read_bytes()
    if raw.startswith(SIGN):
        doc = from_png(raw)
    elif raw.startswith(b"PK"):
        doc = from_charx(raw)
    else:
        try:
            doc = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ZenithError(f"{path}：カードとして読めない") from None
    return upgrade(parse_json(doc, str(path)))


def upgrade(doc):
    """V1・V2 を V3 の形にそろえる。"""
    require(isinstance(doc, dict), "カードは、オブジェクトで書かれている必要がある")
    data = doc.get("data") if doc.get("spec") in ("chara_card_v3", "chara_card_v2") else doc if "first_mes" in doc or "description" in doc else None
    require(isinstance(data, dict) and isinstance(data.get("name"), str) and data["name"].strip(), "キャラクターカードではない")
    data = {**json.loads(json.dumps(DEFAULT)), **data}
    for key, value in DEFAULT.items():
        require(isinstance(data[key], type(value)), f"カードの {key} の形が違う")
    book = data.get("character_book")
    if book is None:
        data.pop("character_book", None)
    else:
        data["character_book"] = lorebook(book)
    return data


def lorebook(doc):
    """世界設定。単独のファイル（spec: lorebook_v3）も、カードの中の物も読む。"""
    if isinstance(doc, dict) and doc.get("spec") == "lorebook_v3":
        doc = doc.get("data")
    require(isinstance(doc, dict) and isinstance(doc.get("entries"), list), "世界設定（Lorebook）ではない")
    doc = {"extensions": {}, **doc, "entries": [{"extensions": {}, "enabled": True, "insertion_order": n, "use_regex": False, **e} for n, e in enumerate(doc["entries"]) if isinstance(e, dict)]}
    for e in doc["entries"]:
        require(isinstance(e.get("keys"), list) and all(isinstance(k, str) for k in e["keys"]) and isinstance(e.get("content"), str), "世界設定の項目に、keys か content が無い")
    return doc


def wrap(data):
    return {"spec": "chara_card_v3", "spec_version": "3.0", "data": {**data, "modification_date": int(time.time())}}


def write(data, path, image=None):
    """拡張子で決める。.json・.png・.charx。PNG には、V2 だけを読む道具のために、V2 の形も入れる。"""
    path, doc = Path(path), wrap(data)
    raw = json.dumps(doc, ensure_ascii=False).encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix == ".json":
        out = json.dumps(doc, ensure_ascii=False, indent=1).encode() + b"\n"
    elif path.suffix == ".png":
        base = Path(image).read_bytes() if image else blank()
        # V2 だけを読む道具には、V3 の新しい項目を渡さない。
        fresh = {"assets", "nickname", "creator_notes_multilingual", "source", "group_only_greetings", "creation_date", "modification_date"}
        old = json.dumps({"spec": "chara_card_v2", "spec_version": "2.0", "data": {k: v for k, v in doc["data"].items() if k not in fresh}}, ensure_ascii=False).encode()
        out = SIGN
        for kind, value in chunks(base):
            if kind == b"tEXt" and value.split(b"\x00", 1)[0].lower() in (b"ccv3", b"chara"):
                continue
            if kind == b"IEND":
                out += pack(b"tEXt", b"chara\x00" + base64.b64encode(old)) + pack(b"tEXt", b"ccv3\x00" + base64.b64encode(raw))
            out += pack(kind, value)
    elif path.suffix == ".charx":
        box = io.BytesIO()
        with zipfile.ZipFile(box, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("card.json", raw)
        out = box.getvalue()
    else:
        raise ZenithError("書き出せるのは .json・.png・.charx")
    path.write_bytes(out)
    return path


# --- 正本との行き来 -----------------------------------------------------------
def fill(text, char, user):
    return re.sub(r"<(?:char|bot)>", char, re.sub(r"\{\{char\}\}", char, re.sub(r"<user>|\{\{user\}\}", user, text, flags=re.I), flags=re.I), flags=re.I).strip()


def adopt(data, who, user="相手"):
    """カード → 正本への提案、最初の一言、作者に見せる注意。年齢は写さない。作者が、自分で確かめて書く。"""
    name = data.get("nickname") or data["name"]
    said = {k: fill(data[k], name, user) for k in ("description", "personality", "scenario", "mes_example")}
    p = {"name": data["name"].strip(), "note": "\n".join(x for x in (said["description"], said["personality"]) if x)[:4000] or "カードに説明が無い"}
    if data.get("nickname"):
        p["short"] = data["nickname"]
    tell = ["年齢は、カードから写さない。成人向けの場面に出すなら、作者が確かめて、正本の age に書く"]
    word = rating.small(p["note"])
    if word:
        tell.append(f"カードに「{word}」とある。18歳未満と読める人物は、性的な場面に出せない")
    for key in ("system_prompt", "post_history_instructions"):
        if data[key].strip():
            tell.append(f"カードの {key} は、使わない。書き手への命令なので、必要な所だけを人物の設定として書き直す：{data[key].strip()[:120]}")
    return {"people": {who: p}}, dict(scene=said["scenario"], first=fill(data["first_mes"], name, user), example=said["mes_example"]), tell


def export(work, who):
    """正本の人物 → カード。秘密は入れない。"""
    p, names = work.people[who], work.names(who)
    rows = [("一人称", "・".join(p.get("self", []))), ("話し方", p.get("voice")), ("欲しいもの", p.get("want")), ("越えない線", p.get("limit")), ("信じていること", p.get("belief")), ("年齢", p.get("age")),
            ("見た目", "、".join(f"{k}は{v}" for k, v in p.get("look", {}).items() if isinstance(v, str)))]
    data = json.loads(json.dumps(DEFAULT))
    data.update(name=p["name"], description="\n".join([x for x in (p.get("role"), p.get("note")) if x] + [f"{t}：{v}" for t, v in rows if v]), creation_date=int(time.time()),
                extensions={"zenith": {"id": who, "rating": work.config.get("rating", "all")}})
    if p.get("short"):
        data["nickname"] = p["short"]
    entries = []
    for f in work.facts.values():
        if "secret" in f or f.get("known", ["*"]) != ["*"]:
            continue
        mine = any(n in f["text"] for n in names)
        keys = sorted({n for w in work.people for n in work.names(w) if n in f["text"]} | set(re.findall(r"[一-龠々]{2,}|[ァ-ヴー]{3,}", f["text"])))
        entries.append(dict(keys=keys, content=f["text"], extensions={}, enabled=True, insertion_order=len(entries), use_regex=False, constant=mine, name=f["id"]))
    if entries:
        data["character_book"] = dict(name=work.config["title"], extensions={}, entries=entries)
    left = [f["id"] for f in work.facts.values() if "secret" in f or f.get("known", ["*"]) != ["*"]]
    return data, left


def wake(session, user, room=1200):
    """世界設定のうち、いまの話に鍵の語が出ている物。正規表現の鍵は、他人の書いた式を動かさないため、使わない。"""
    if "book" not in session.doc:
        return []
    path = (session.root / session.doc["book"]).resolve()
    require(path.is_relative_to(session.root.resolve()), "book は、RP のフォルダの中に置く")
    doc, out = lorebook(load(path)), []
    said = [*session.said(), user]
    depth = doc.get("scan_depth")
    recent = "\n".join(said[-depth:] if type(depth) is int and depth > 0 else said[-8:])
    for e in sorted((e for e in doc["entries"] if e["enabled"] and not e["use_regex"]), key=lambda e: e["insertion_order"]):
        near = recent if e.get("case_sensitive") else recent.casefold()
        hit = [k for k in e["keys"] if k and (k if e.get("case_sensitive") else k.casefold()) in near]
        more = e.get("secondary_keys") or []
        if not (e.get("constant") or hit and (not (e.get("selective") and more) or any(k.casefold() in near.casefold() for k in more))):
            continue
        # 行頭の @@ は、ほかの道具への指示（デコレーター）。中身ではない。
        text = fill(re.sub(r"^@@.*\n?", "", e["content"], flags=re.M), session.work.name(session.cast[0]), session.work.name(session.me))
        if text and len(text) <= room:
            room -= len(text)
            out.append(re.sub(r"\s*\n\s*", "　", text))
    return out
