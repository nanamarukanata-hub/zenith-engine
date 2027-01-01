"""取材の記録。原文、リンク、照合の済んだ書き抜き、空振りを、1つの題につき1つのフォルダに残す。

    ask.json       知りたいことと、論点
    sources/       取ってきた頁。原文のままで、書き換えない
    sources.jsonl  どこから、いつ取ったか。元にしている資料
    links.jsonl    頁にあったリンクと、その行
    notes.jsonl    書き抜き。引用が原文にあると確かめた物だけが入る
    log.jsonl      探した言葉、空振り、書き抜きが増えた数
"""
from bisect import bisect_right
from contextlib import nullcontext
import json
from pathlib import Path
import re
import time
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit

from ..base import ZenithError, digest, load, norm, parse_json, read_text, require, save, shape, text, write_text
from ..lang.kana import NUMBER, numbers
from ..store.transaction import exclusive

# 論点を決めずに始めた時の、物語のための6つ。words は、資料の中を探す時に足す語。
POINTS = (
    ("word", "そこで働く人、暮らす人が、物と作業と失敗を何と呼ぶか", "呼ぶ 用語 俗称 隠語 通称 という"),
    ("step", "一日と一つの仕事を、何からどの順でするか", "手順 まず 次に 最後 準備 点検 交代 当番 時間"),
    ("sense", "音、匂い、重さ、温度、体の痛む所", "音 匂い 臭い 重い 冷たい 暑い 痛い 手触り 湿気 眩しい"),
    ("rule", "法律、資格、しきたり。してはいけないことと、その理由", "法律 資格 禁止 義務 規則 免許 しきたり 罰"),
    ("fail", "実際に起きた事故と困りごと。素人が間違えること", "事故 失敗 故障 危険 死亡 遭難 困る 誤解 間違い"),
    ("when", "いつの、どこの話か。変わったのはいつか", "年 当時 廃止 開始 導入 現在 昭和 明治 地方"),
)
KINDS = {"fact": "事実", "sense": "手触り", "counter": "食い違い"}
SHORT, LONG, SAME = 6, 200, 0.5
DIGITS = re.compile(r"\d+(?:\.\d+)?")
ENOUGH = re.compile(r"(?<![0-9〇一二三四五六七八九十百千])十分(?!間|後|前|ほど|以|おき|ごと|おくれ|遅れ)")      # 「足りている」のほう
TRACK = re.compile(r"^(?:utm_.*|fbclid|gclid|ref|source)$")


def address(url):
    """同じ頁かを比べる形。http と https、www、末尾の /、追跡の印の違いを消す。"""
    at = urlsplit(url.strip())
    asked = urlencode([(k, v) for k, v in parse_qsl(at.query, keep_blank_values=True) if not TRACK.match(k)])
    return (at.hostname or "").removeprefix("www.") + (at.path.rstrip("/") or "") + (f"?{asked}" if asked else "")


def amounts(value):
    """文の中の数。単位の付いた漢数字も、算用数字と同じ値にする。"""
    flat = ENOUGH.sub(" ", re.sub(r"(?<=\d),(?=\d{3})", "", unicodedata.normalize("NFKC", value)))
    return {float(n) for n, *_ in numbers(flat)} | {float(x) for x in DIGITS.findall(NUMBER.sub(" ", flat))}


class Source:
    """原文1つ。引用を探し、行番号で返す。"""

    def __init__(self, body):
        self.lines, self.starts, parts, at = body.split("\n"), [], [], 0
        for line in self.lines:
            self.starts.append(at)
            parts.append(norm(line))
            at += len(parts[-1])
        self.flat = "".join(parts)

    def find(self, quote):
        """(始まりの行, 終わりの行)。数の途中から写した引用は、見つからなかったことにする。"""
        want, at = norm(quote), -1
        while want and (at := self.flat.find(want, at + 1)) >= 0:
            before, after = self.flat[at - 1:at], self.flat[at + len(want):at + len(want) + 1]
            if not (want[0].isdigit() and before and (before.isdigit() or before in ".,-−–")) and not (want[-1].isdigit() and after.isdigit()):
                return bisect_right(self.starts, at), bisect_right(self.starts, at + len(want) - 1)
        return None

    def sentences(self):
        return {s for s in re.split(r"[。！？!?]", self.flat) if len(s) >= 12}


class Dig:
    def __init__(self, root, work=None):
        self.root, self.work = Path(root), work
        require((self.root / "ask.json").is_file(), f"{self.root.name}：この題の取材が無い。`zenith dig new` で始める")
        self.ask = load(self.root / "ask.json")
        self.sources, self.links, self.notes, self.log = (self._rows(n) for n in ("sources", "links", "notes", "log"))
        self._text = {}

    def _rows(self, name):
        path = self.root / f"{name}.jsonl"
        return [parse_json(line, f"{path} {n}行") for n, line in enumerate(read_text(path).split("\n"), 1) if line.strip()] if path.is_file() else []

    def _add(self, name, rows):
        """書く直前に読み直して足す。ほかの窓が先に書いた分を、消さない。"""
        if rows:
            path = self.root / f"{name}.jsonl"
            old = read_text(path) if path.is_file() else ""
            write_text(path, old + "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
            getattr(self, name).extend(rows)

    def add_log(self, row):
        with self.alone():
            self._add("log", [row])

    def alone(self):
        return exclusive(self.work.root) if self.work else nullcontext()

    def text(self, key):
        if key not in self._text:
            self._text[key] = Source(read_text(self.root / "sources" / f"{key}.txt"))
        return self._text[key]

    def point(self, key):
        return next((p for p in self.ask["points"] if p["id"] == key), None)

    def spots(self):
        """頁の場所 → 資料。頼んだ URL と、着いた URL の両方。"""
        return {address(u): s["id"] for s in reversed(self.sources) for u in (s["url"], s.get("from", s["url"]))}

    def has(self, url):
        return self.spots().get(address(url))

    def put(self, url, made, asked=None, origin=None, date=None):
        """頁を1つ残す。→ 番号。"""
        with self.alone():
            self.sources = self._rows("sources")
            mark = digest(made["text"])
            same = next((s["id"] for s in self.sources if s["sha256"] == mark), None)
            require(not same, f"{same} と中身が同じ")
            key = f"s{len(self.sources) + 1:02}"
            write_text(self.root / "sources" / f"{key}.txt", made["text"])
            row = dict(id=key, url=url, title=made["title"], site=made["site"], date=date or made["date"], edited=made["edited"], origin=origin or "", got=time.strftime("%Y-%m-%d"), chars=len(made["text"]), sha256=mark)
            self._add("sources", [{**{k: v for k, v in row.items() if v != ""}, **({"from": asked} if asked and address(asked) != address(url) else {})}])
            seen, rows = set(), []
            for x in made["links"]:
                if address(x["url"]) not in seen and address(x["url"]) != address(url):
                    seen.add(address(x["url"]))
                    rows.append(dict(source=key, **x))
            self._add("links", rows[:400])
        return key

    def keep(self, rows):
        """書き抜きを照合し、原文にある物だけを残す。→ (残した数, 直す所)。"""
        good, bad, had = [], [], {(n["source"], n["point"], norm(n["quote"])) for n in self.notes}
        for n, row in enumerate(rows, 1):
            try:
                made = self._check(row, f"{n}件目")
            except ZenithError as error:
                bad.append(str(error))
                continue
            mark = (made["source"], made["point"], norm(made["quote"]))
            if mark not in had:
                had.add(mark)
                good.append(made)
        with self.alone():
            self._add("notes", good)
            self._add("log", [dict(do="keep", new=len(good), sources=len(self.sources))])
        return len(good), bad

    def _check(self, row, where):
        shape(row, "point source quote say", "kind fact who", where)
        quote, say, kind = text(row["quote"], f"{where} quote"), text(row["say"], f"{where} say").strip(), row.get("kind", "fact")
        require(self.point(row["point"]), f"{where}：論点 {row['point']} は無い（{'・'.join(p['id'] for p in self.ask['points'])}）")
        require(any(s["id"] == row["source"] for s in self.sources), f"{where}：資料 {row['source']} は無い")
        require(kind in KINDS, f"{where}：kind は {'・'.join(KINDS)} のどれか")
        size = len(norm(quote))
        require(SHORT <= size <= LONG, f"{where}：quote は {SHORT}〜{LONG}字（いま{size}字）")
        at = self.text(row["source"]).find(quote)
        require(at, f"{where}：引用が {row['source']} に無い。一字一句そのまま、数は頭から写す：「{quote[:40]}」")
        extra = {x for x in amounts(say) if x > 3} - amounts(quote)
        require(not extra, f"{where}：say の数（{'・'.join(f'{x:g}' for x in sorted(extra))}）が、引用に無い")
        require(norm(say) not in norm(quote) or len(norm(say)) < 15, f"{where}：say が、原文の写しになっている。自分の言葉で書く")
        if self.work:
            require(row.get("fact") in (None, *self.work.facts), f"{where}：事実 {row.get('fact')} が、正本に無い")
            lost = [w for w in row.get("who", []) if w not in self.work.people]
            require(not lost, f"{where}：人物 {'・'.join(map(str, lost))} が、正本にいない")
        return dict(point=row["point"], source=row["source"], line=list(at), quote=quote.strip(), say=say, kind=kind, **{k: row[k] for k in ("fact", "who") if row.get(k)})

    def families(self):
        """資料 → 系統。元が同じ頁と、文の半分以上が重なる頁は、いくつあっても1つの証拠と数える。"""
        root, where, said = {}, {}, {}
        for s in self.sources:
            key = address(s.get("origin") or s["url"])
            mine = said[s["id"]] = self.text(s["id"]).sentences()
            twin = where.get(key) or next((o for o, his in said.items() if o != s["id"] and mine and his and len(mine & his) >= SAME * min(len(mine), len(his))), None)
            root[s["id"]] = root.get(twin, s["id"])
            for spot in {key, address(s["url"])}:
                where.setdefault(spot, s["id"])
        return root

    def tally(self):
        """論点ごとの (書き抜きの数, 系統の数, 食い違いの数)。"""
        kin, out = self.families(), {}
        for p in self.ask["points"]:
            mine = [n for n in self.notes if n["point"] == p["id"]]
            out[p["id"]] = (len(mine), len({kin[n["source"]] for n in mine}), sum(n["kind"] == "counter" for n in mine))
        return out

    def advice(self):
        """次の一手。止めどきは、手応えではなく数で決める。"""
        if not self.sources:
            return "`zenith dig find` か、使っている AI の検索で探し、URL を `zenith dig get` へ渡す"
        kept = [r["sources"] for r in self.log if r["do"] == "keep"]
        if not kept or kept[-1] < len(self.sources):
            return "`zenith dig ask` で票を出し、返事を `zenith dig keep` で照合する"
        tally = self.tally()
        empty, thin = [k for k, v in tally.items() if not v[0]], [k for k, v in tally.items() if v[1] == 1]
        if empty and self.dry():
            return f"止める。資料を足しても増えていない。{'・'.join(empty)} は、分からないまま残す"
        if empty:
            return f"{'・'.join(empty)} が空。`zenith dig leads` でたどる先を見るか、言葉を変えて探す"
        return "足りた。`zenith dig pack` で場面へ渡す" + (f"。{'・'.join(thin)} は1つの系統だけが根拠なので、筋の要になるなら、もう1つ探す" if thin else "")

    def dry(self):
        """資料を足しても書き抜きが増えない状態が、2回続いたか。"""
        last = [r for r in self.log if r["do"] == "keep"][-2:]
        return len(last) == 2 and not any(r["new"] for r in last) and last[0]["sources"] < last[1]["sources"]


def home(name, work=None):
    """題 → フォルダ。作品の中なら research/ の下、外なら、書かれた場所そのもの。"""
    if work is None:
        return Path(name)
    require(not re.search(r'[\\/:*?"<>|\x00-\x1f]', name) and name.strip(". "), f"{name}：題に、フォルダの名前に使えない字がある")
    return work.root / "research" / name


def start(root, ask, points=(), work=None):
    root = Path(root)
    require(not (root / "ask.json").exists(), f"{root.name}：もう始めている")
    require(len(points) <= 12, "論点は12個まで。多すぎると、どれも浅くなる")
    rows = [dict(id=f"p{n}", text=text(p, "--point")) for n, p in enumerate(points, 1)] or [dict(id=k, text=t, words=w) for k, t, w in POINTS]
    save(root / "ask.json", dict(title=root.name, ask=text(ask, "--ask"), points=rows))
    return Dig(root, work)


def every(work):
    """作品の取材を全部。"""
    return [Dig(p.parent, work) for p in sorted((work.root / "research").glob("*/ask.json"))]
