"""訳。台詞の ID ごとに、訳と「どの原文から訳したか」の指紋を持つ。原文が変われば、古いと分かる。"""
import json
import re
from xml.etree import ElementTree

from ..base import load, read_text, require, write_text
from .zs import everything, fingerprint, speaking

CODE = re.compile(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*")


def file_of(folder, lang):
    require(CODE.fullmatch(lang), f"言語の符号（en、zh-Hant など）ではない：{lang}")
    return folder / "lang" / f"{lang}.json"


def words(folder, lang):
    path = file_of(folder, lang)
    return load(path) if path.is_file() else {}


def state(script, have):
    """→ 訳が無い ID、原文が変わって古い ID、台本に無くなった ID。"""
    now = {r["id"]: fingerprint(r["text"]) for _, r in everything(script) if speaking(r) and "id" in r}
    return dict(missing=[k for k in now if k not in have], stale=[k for k in now if k in have and have[k]["from"] != now[k]],
                gone=sorted(have.keys() - now.keys()), done=sum(k in have and have[k]["from"] == v for k, v in now.items()))


def take(raw):
    """XLIFF 1.2 → (言語, {ID: 訳})。訳した時の原文から指紋を作るので、その間に原文が変わっても見分けられる。"""
    require("<!DOCTYPE" not in raw and "<!ENTITY" not in raw, "XLIFF に DOCTYPE か ENTITY がある。訳の書き出しをやり直す")
    try:
        root = ElementTree.fromstring(raw.lstrip("\ufeff").encode())
    except ElementTree.ParseError as error:
        require(False, f"XLIFF が読めない：{error}")
    require(root.tag.endswith("}xliff") or root.tag == "xliff", "XLIFF ではない")
    require(root.get("version", "").startswith("1."), f"読めるのは XLIFF 1.2（これは {root.get('version')}）")
    local = lambda e: e.tag.rsplit("}", 1)[-1]  # noqa: E731
    lang, out = None, {}
    for file in (e for e in root.iter() if local(e) == "file"):
        lang = lang or file.get("target-language")
        require(file.get("target-language") in (None, lang), "1つの XLIFF に、2つの言語が入っている")
        for unit in (e for e in file.iter() if local(e) == "trans-unit"):
            part = {local(e): "".join(e.itertext()) for e in unit if local(e) in ("source", "target")}
            if part.get("target", "").strip():
                out[unit.get("id")] = {"from": fingerprint(part.get("source", "")), "text": part["target"].strip()}
    require(lang, "XLIFF に target-language が無い")
    return lang, out


def bring(folder, path, script):
    """訳を取り込む。台本に無い番号は入れずに知らせる。"""
    lang, new = take(read_text(path))
    known = {r["id"] for _, r in everything(script) if speaking(r) and "id" in r}
    old = words(folder, lang)
    have = {**old, **{k: v for k, v in new.items() if k in known}}
    write_text(file_of(folder, lang), json.dumps(have, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    s = state(script, have)
    return dict(lang=lang, file=str(file_of(folder, lang)), taken=len(new.keys() & known), changed=sum(old.get(k) != v for k, v in new.items() if k in known),
                unknown=sorted(new.keys() - known), missing=len(s["missing"]), stale=s["stale"])


def languages(folder):
    return sorted(p.stem for p in (folder / "lang").glob("*.json")) if (folder / "lang").is_dir() else []
