"""手元の表や JSON を、1行1件の原作資料（JSONL）にそろえる。読めない行は捨てずに、未変換として返す。

読める物：CSV・TSV、Markdown の表、JSON・JSONL、YAML（PyYAML がある時だけ）。見出しは日本語でも英語でもよい。
"""
from collections import Counter
import csv
import io
import json
from pathlib import Path
import re

from ..base import ZenithError, digest, require
from ..voice.gather import decode

COLUMN = {
    "id": "id no 番号 event_id",
    "kind": "kind 種類 種別",
    "work": "work title 作品 作品名 原作",
    "who": "who name character speaker from 人物 人物名 名前 氏名 話者 本人 キャラ キャラクター キャラクター名 使い手",
    "to": "to target 相手 対象 聞き手",
    "aka": "aka alias aliases 別名 略称 通称 愛称 呼び名",
    "self": "self pronoun 一人称 自称",
    "call": "call calls address observed_address 呼称 呼び方 呼称または名義 二人称",
    "tie": "tie ties relation relations relationship relationships relationship_status 関係 関係性 続柄 間柄",
    "power": "power powers ability abilities skill skills 能力 能力名 技 技名 術 異能 スキル 特技",
    "event": "event events fact facts 出来事 できごと 事件 事実 命題 限定した命題",
    "never": "never taboo guardrails 禁じ手 禁止 禁止事項 しないこと 越えない線",
    "attr": "attr attribute 項目 属性",
    "value": "value 値",
    "text": "text summary description 内容 説明 要約 概要 効果 紹介",
    "limit": "limit cost 限界 制約 代償 制限 条件 発動条件",
    "words": "words mark 目印 キーワード",
    "known": "known 知る人 知っている人 既知",
    "at": "at since start 時点 時期 解禁 初登場 登場 開始 話数 話 章",
    "until": "until end まで 終了",
    "ver": "ver version 版 媒体 バージョン",
    "class": "class evidence_level 区分 分類 確度 扱い",
    "src": "src source sources source_ids evidence_id reference 出典 根拠 出所 参照 典拠 一次 照合先",
    "note": "note context 備考 メモ 注 補足 文脈",
}
KEY = {word: key for key, words in COLUMN.items() for word in words.split()}
SECTION = {**{w: k for k in ("call", "tie", "power", "event", "never") for w in COLUMN[k].split()},
           **dict.fromkeys("person people persons characters 人物 人物表 登場人物 キャラクター".split(), "person"), **dict.fromkeys("fact facts 属性".split(), "fact")}
CLASS = {word: key for key, words in {
    "official": "official canon confirmed 公式 公式事実 事実 確定 原作 作中", "spec": "spec 仕様 ゲーム仕様 システム", "guess": "guess fan 推測 推定 考察 仮説 未確認 噂 inherited_review_required",
    "if": "if 別分岐 パラレル", "dropped": "dropped 廃棄 没 没設定 撤回 却下 誤り"}.items() for word in words.split()}
NEED = {"person": "who", "call": "who to say", "tie": "who to say", "power": "who say", "event": "text", "never": "who text", "fact": "who attr say"}
ORDER = "id kind work who to attr say text limit aka self words known at until ver class src note".split()
MANY = ("aka", "self", "words", "known")


def split(value):
    """「A、B」「A/B」も、配列も、{名前: 時点} も、文字の一覧にする。"""
    if isinstance(value, dict):
        return [f"{k}:{v}" if v not in (None, "", True) else str(k) for k, v in value.items()]
    return [w for w in (str(x).strip() for x in (value if isinstance(value, list) else re.split(r"[、,，／/\n;；]", str(value)))) if w]


def flat(value):
    return "、".join(split(value)) if isinstance(value, (dict, list)) else str(value).strip()


def convert(item, hint, base):
    """見出しの付いた1件を、資料の行にする。人物の表は、属性や能力の行にも分かれる。"""
    cell, rest = {}, {}
    for k, v in item.items():
        if v in (None, "", [], {}):
            continue
        name = str(k).strip()
        key = KEY.get(name.lower())
        if name.lower() == "status":
            key = "tie" if "to" in {KEY.get(str(x).strip().lower()) for x in item} else "class"
        (cell if key else rest)[key or name] = v
    if "to" in cell and "aka" in cell and "call" not in cell:
        cell["call"] = cell.pop("aka")
    kind = SECTION.get(str(cell.pop("kind", "")).strip().lower()) or hint
    kind = kind or next((k for k in ("call", "tie") if k in cell and "to" in cell), None) or ("fact" if "attr" in cell and "value" in cell else None)
    kind = kind or ("person" if {"aka", "self"} & cell.keys() else None) or next((k for k in ("power", "never", "event") if k in cell), "person" if "who" in cell and "to" not in cell else None)
    if kind is None:
        return None
    row = {k: split(cell[k]) if k in MANY else flat(cell[k]) for k in ORDER if k in cell and k != "kind"}
    if "at" in row and "until" not in row and re.search("[〜～~]", row["at"]):
        row["at"], row["until"] = (x.strip() for x in re.split("[〜～~]", row["at"], maxsplit=1))
        row = {k: v for k, v in row.items() if v}
    if "class" in row:
        row["class"] = CLASS.get(row["class"].lower(), row["class"])
    row = dict(base, **row, kind=kind)
    more = []
    share = {k: row[k] for k in ("work", "who", "ver", "class", "src") if k in row}
    if kind == "person":
        # 人物の表の、決まった項目に当たらない列（年齢、身長など）は、1つずつ属性の行にする。
        more += [dict(share, kind="fact", attr=k, say=flat(v)) for k, v in rest.items()]
        for name in ("call", "tie"):
            if isinstance(cell.get(name), dict):
                more += [dict(share, kind=name, to=str(to), say=flat(v)) for to, v in cell[name].items()]
        for name in ("power", "never"):
            for v in cell[name] if isinstance(cell.get(name), list) else split(cell.get(name, "")):
                found = convert(v, name, share) if isinstance(v, dict) else [dict(share, kind=name, **{"say" if name == "power" else "text": str(v)})]
                more += found or []
    else:
        main = cell.get(kind) if kind != "fact" else cell.get("value", cell.get("say"))
        if main is not None:
            row["text" if kind in ("event", "never") else "say"] = flat(main)
        elif kind == "power" and "text" in row and "say" not in row:
            row["say"] = row.pop("text")
        if rest:
            row["note"] = "／".join(filter(None, [row.get("note"), *(f"{k}：{flat(v)}" for k, v in rest.items())]))
    return [row, *more]


def markdown(raw):
    """見出しの下の表を、見出しを手がかりに読む。"""
    head, hint = None, None
    for n, line in enumerate(raw.split("\n"), 1):
        line = line.strip()
        if line.startswith("#"):
            head, hint = None, next((k for w, k in SECTION.items() if len(w) > 1 and w in line), None)
        elif not line.startswith("|"):
            head = None
        elif re.fullmatch(r"[|\s:\-]+", line):
            continue
        else:
            cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip("|"))]
            if head is None:
                head = cells
            else:
                yield f"{n}行目", hint, dict(zip(head, cells, strict=False))


def document(doc, hint=None, where=""):
    """節ごとの JSON と YAML。人物名を見出しにした形も読む。"""
    if isinstance(doc, list):
        for n, item in enumerate(doc, 1):
            yield f"{where}{n}件目", hint, item
        return
    for name, inner in doc.items():
        kind = SECTION.get(str(name).strip().lower())
        if kind and isinstance(inner, list):
            yield from document(inner, kind, f"{name} ")
        elif isinstance(inner, dict) and (kind in (None, "person")):
            if kind == "person" and all(isinstance(v, dict) for v in inner.values()):
                yield from document(inner, "person")
            else:
                yield str(name), "person", {"who": name, **inner}
        elif isinstance(inner, list) and inner and isinstance(inner[0], dict):
            yield from document(inner, hint, f"{name} ")


def items(path):
    """(どこにあったか, 見出しから分かった種類, 1件) を並べる。最後に、資料に書かれた作品名を返す。"""
    raw, kind = decode(path), Path(path).suffix.lower()
    if kind in (".csv", ".tsv"):
        return [(f"{n}行目", None, r) for n, r in enumerate(csv.DictReader(io.StringIO(raw), delimiter="\t" if kind == ".tsv" else ","), 2)], ""
    if kind in (".md", ".markdown"):
        return list(markdown(raw)), ""
    if kind in (".jsonl", ".ndjson"):
        out = []
        for n, line in enumerate(raw.split("\n"), 1):
            if line.strip():
                try:
                    out.append((f"{n}行目", None, json.loads(line)))
                except json.JSONDecodeError:
                    out.append((f"{n}行目", None, line))
        return out, ""
    if kind == ".json":
        try:
            doc = json.loads(raw)
        except json.JSONDecodeError as error:
            raise ZenithError(f"{path}：JSON として読めない（{error.lineno}行 {error.colno}字）") from None
    elif kind in (".yaml", ".yml"):
        try:
            import yaml
        except ImportError:
            raise ZenithError(f"{path}：YAML を読むには PyYAML が要る（pip install pyyaml）。CSV か JSON にすれば、そのまま読める") from None
        try:
            doc = yaml.safe_load(raw)
        except yaml.YAMLError as error:
            raise ZenithError(f"{path}：YAML として読めない（{str(error).splitlines()[0]}）") from None
    else:
        raise ZenithError(f"{path}：CSV・TSV・JSON・JSONL・YAML・Markdown の表のどれかで渡す")
    require(isinstance(doc, (dict, list)), f"{path}：表か、項目の付いた一覧が要る")
    title = next((str(v) for k, v in doc.items() if KEY.get(str(k).lower()) == "work" and isinstance(v, str)), "") if isinstance(doc, dict) else ""
    return list(document(doc)), title


def gather(paths, title=""):
    """(資料の行, 未変換, ファイルごとの件数)。"""
    rows, left, report, seen = [], [], [], {}
    for path in paths:
        name, count = Path(path).name, Counter()
        found, own = items(path)
        for where, hint, item in found:
            base = dict(work=title or own or Path(path).stem)
            made = convert(item, hint, base) if isinstance(item, dict) else None
            lack = "種類が分からない" if made is None else "、".join(k for k in NEED[made[0]["kind"]].split() if not made[0].get(k))
            if made is None or lack:
                left.append(dict(file=name, where=where, why=lack if made is None else f"{lack} が無い", raw=json.dumps(item, ensure_ascii=False)))
                count["未変換"] += 1
                continue
            for row in made:
                if all(row.get(k) for k in NEED[row["kind"]].split()):
                    row["src"] = row.get("src") or ""
                    core = digest({k: v for k, v in row.items() if k not in ("id", "src", "note")})
                    if core in seen:
                        # 同じことを書いた行は1つにし、根拠だけを足す。
                        old = seen[core]
                        old["src"] = "／".join(dict.fromkeys(filter(None, [*old.get("src", "").split("／"), row["src"]])))
                        continue
                    row.setdefault("id", f"{row['kind']}-{core[:7]}")
                    seen[core] = row
                    rows.append(row)
                    count[row["kind"]] += 1
        report.append(dict(file=name, **count))
    return [{k: r[k] for k in ORDER if r.get(k) not in (None, "", [])} for r in rows], left, report


def ask(left):
    """読めなかった行を、直して読ませ直すための表（TSV）。"""
    out = io.StringIO()
    w = csv.writer(out, delimiter="\t", lineterminator="\n")
    w.writerow(["資料", "場所", "読めなかった理由", "中身"])
    w.writerows([x["file"], x["where"], x["why"], x["raw"]] for x in left)
    return out.getvalue()
