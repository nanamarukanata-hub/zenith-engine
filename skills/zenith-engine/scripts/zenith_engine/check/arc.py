"""構成の検査。書く前の計画（arc.json）で、節目の抜けと位置、山の高さ、同じ強さの続きを見る。

型は1つだけで、1冊（kind が book）にしか当てない。強さは、作者か設計役が書いた値を使い、本文からは推し量らない。
知らせは警告まで。確定は止めない。作者が型から外すと決め、理由を書いた所では鳴らさない。
"""
from ..base import ZenithError, load, require, shape, text, whole
from ..store.timeline import place, tag
from .rules import make

NAME = "arc.json"
KINDS = {"book": "1冊", "short": "短編", "episode": "連載の1話", "game": "台本", "table": "卓上ゲーム"}
# 節目：名前と、来てよい幅（％）。references/bunko.md の4の表と同じ段。前後に少し余裕を持たせてある。
POINTS = {
    "tie": ("断れない事情", 2, 17),
    "commit": ("戻れなくなる選択", 12, 32),
    "shift": ("目的の意味が変わる事実", 40, 60),
    "wound": ("主人公の誤りが、大切な相手を傷つける", 58, 82),
    "settle": ("変わった考え方だから取れる手での決着", 75, 96),
    "after": ("払った代償の見える日常", 90, 100),
}
ORDER = list(POINTS)
LEAST = 40000   # これより短い物は、1冊と書いてあっても割合を当てない
RUN = 3         # 同じ強さが、いくつ続いたら知らせるか
LATE = 70       # ここから後ろに、いちばん高い山が要る
SAMPLE = {
    "kind": "book",
    "rows": [{"at": 1, "chars": 9000, "force": 3, "what": "この章で起きることを1行で"},
             {"at": 2, "chars": 9500, "force": 2, "what": "断ろうとした理由と、断れなくなる事情", "point": "tie"},
             {"at": [3, 1], "chars": 3000, "force": 4, "what": "場面ごとに分けて書いてもよい", "point": "commit"}],
    "skip": {"after": "型から外すなら、節目の名前と理由。例：代償は決着の最後の1行で見せる"}}


class Arc:
    """1冊ぶんの計画。"""

    def __init__(self, work, path=None):
        path = path or work.root / NAME
        require(path.is_file(), f"{path.name} が無い。`zenith arc --new` でひな形を置く")
        doc = load(path)
        shape(doc, "kind rows", "skip note", NAME)
        self.kind, self.skip = doc["kind"], doc.get("skip", {})
        require(self.kind in KINDS, f"{NAME}：kind は {'・'.join(f'{k}（{v}）' for k, v in KINDS.items())}")
        require(work.config["form"] == "novel" or self.kind in ("game", "table"), f"{NAME}：台本の作品には、kind に game か table を書く。1冊の割合は当てない")
        require(isinstance(self.skip, dict) and self.skip.keys() <= {*POINTS, "peak"}, f"{NAME}：skip に書けるのは {'・'.join([*POINTS, 'peak'])}")
        for key, why in self.skip.items():
            text(why, f"{NAME}：skip.{key}（外す理由）")
        require(isinstance(doc["rows"], list) and doc["rows"], f"{NAME}：rows が空")
        self.rows, last = [], (-1, -1)
        for row in doc["rows"]:
            at = f"{NAME}：rows"
            shape(row, "at what", "chars force point why", at)
            here = place(row["at"], at + ".at")
            require(here > last, f"{at}：{tag(here)} の順番が前後している")
            text(row["what"], f"{at}（{tag(here)}）.what")
            points = [row["point"]] if isinstance(row.get("point"), str) else row.get("point", [])
            require(isinstance(points, list) and set(points) <= POINTS.keys(), f"{at}（{tag(here)}）.point は {'・'.join(POINTS)}")
            if "chars" in row:
                whole(row["chars"], f"{at}（{tag(here)}）.chars", 1)
            if "force" in row:
                require(whole(row["force"], f"{at}（{tag(here)}）.force", 1) <= 10, f"{at}（{tag(here)}）.force は1〜10")
            if "why" in row:
                text(row["why"], f"{at}（{tag(here)}）.why")
            self.rows.append(dict(row, at=here, points=points))
            last = here
        self._measure(work)

    def _measure(self, work):
        """各行が、全体の何％から何％までか。字数が無ければ、書いてある行の平均とみなす。"""
        given = [r["chars"] for r in self.rows if "chars" in r]
        self.guessed = len(self.rows) - len(given)
        mean = sum(given) / len(given) if given else 1
        sizes = [r.get("chars", mean) for r in self.rows]
        total, here = sum(sizes), 0
        self.chars = round(total) if given else None
        for row, size in zip(self.rows, sizes, strict=True):
            row["from"], here = 100 * here / total, here + size
            row["to"] = 100 * here / total

    @property
    def whole(self):
        """1冊の割合を当てるか。"""
        return self.kind == "book" and (self.chars is None or self.chars >= LEAST)


def span(row):
    return f"{row['from']:.0f}〜{row['to']:.0f}％"


def points(arc):
    where = {p: [r for r in arc.rows if p in r["points"]] for p in POINTS}
    off = set()
    for p, (name, low, high) in POINTS.items():
        if p in arc.skip:
            continue
        rows = where[p]
        if not rows:
            yield make("arc_missing", None, "", name, point=p)
        elif not any("why" in r or r["from"] < high and r["to"] > low for r in rows):
            off.add(p)
            r = rows[0]
            yield make("arc_place", None, r["what"], f"{name}が、{tag(r['at'])}（{span(r)}）に来る。目安は{low}〜{high}％", point=p)
    for a, b in zip(ORDER, ORDER[1:], strict=False):
        if where[a] and where[b] and not {a, b} & (off | arc.skip.keys()):
            first, then = where[a][0], where[b][-1]
            if then["at"] < first["at"] and "why" not in first and "why" not in then:
                yield make("arc_order", None, then["what"], f"{POINTS[b][0]}（{tag(then['at'])}）が、{POINTS[a][0]}（{tag(first['at'])}）より先に来る", point=b)


def peaks(arc):
    rows = [dict(r, mid=(r["from"] + r["to"]) / 2) for r in arc.rows if "force" in r]
    if "peak" in arc.skip or len(rows) < 3:
        return
    top = lambda low, high: max((r for r in rows if low <= r["mid"] < high), key=lambda r: r["force"], default=None)  # noqa: E731
    first, middle, last = top(0, 50), top(50, LATE), top(LATE, 101)
    late = max((r for r in (middle, last) if r), key=lambda r: r["force"], default=None)
    if first and late and late["force"] <= first["force"] and "why" not in first:
        yield make("arc_peak", None, first["what"], f"前半の{tag(first['at'])}が{first['force']}、後半は高くても{late['force']}（{tag(late['at'])}）", point="peak")
    elif middle and last and last["force"] < middle["force"] and "why" not in middle:
        yield make("arc_peak", None, middle["what"], f"{tag(middle['at'])}（{span(middle)}）が{middle['force']}、その後は高くても{last['force']}（{tag(last['at'])}）", point="peak")


def level(arc):
    """同じ強さが続く所。どれかの行に理由があれば、わざと続けていると見なす。"""
    run = []
    for r in [*arc.rows, {}]:
        if run and r.get("force") == run[0]["force"]:
            run.append(r)
            continue
        if len(run) >= RUN and not any("why" in x for x in run):
            yield make("arc_flat", None, run[0]["what"], f"{tag(run[0]['at'])}から{tag(run[-1]['at'])}まで、{len(run)}つ続けて強さ{run[0]['force']}", point=str(arc.rows.index(run[0]) + 1))
        run = [r] if "force" in r else []


def inspect(arc):
    found, unseen = [], []
    if arc.whole:
        found += [*points(arc), *peaks(arc)]
    elif arc.kind == "book":
        unseen.append(f"全体が{arc.chars:,}字（{LEAST:,}字未満）なので、1冊の割合を当てていない。短編なら kind を short にする")
    else:
        unseen.append(f"{KINDS[arc.kind]}には、1冊の割合を当てない。節目の抜け、位置、山の高さは見ていない")
    if arc.kind in ("book", "short", "episode"):
        found += level(arc)
        if arc.guessed:
            unseen.append(f"字数の無い行が{arc.guessed}つある。{'ほかの行の平均' if arc.chars else 'どれも同じ長さ'}とみなした")
        blank = sum("force" not in r for r in arc.rows)
        if blank:
            unseen.append(f"強さの無い行が{blank}つある。その行は、山の高さと続き方を見ていない")
    unseen.append("節目に書いた出来事が、本当にその働きをするか、面白いかは見ていない")
    return dict(findings=found, unseen=unseen)


def brief(work):
    """設計役の票と現在地に出す分。計画が無ければ空。読めない計画は、止めずに知らせる。→ (行の並び, 気になる所)"""
    if not (work.root / NAME).is_file():
        return [], []
    try:
        arc = Arc(work)
    except ZenithError as error:
        return [], [f"構成の計画が読めない：{error}"]
    rows = [f"{tag(r['at'])}" + (f"（{span(r)}）" if arc.whole else "") + (f"　強さ{r['force']}" if "force" in r else "") + f"：{r['what']}"
            + "".join(f"【{POINTS[p][0]}】" for p in r["points"]) + (f"　わざと：{r['why']}" if "why" in r else "") for r in arc.rows]
    return rows, [f"{f['title']}：{f['detail']}" for f in inspect(arc)["findings"]]


def table(arc, result):
    """計画を1枚で見る表。強さは棒の長さ。"""
    out = [f"{KINDS[arc.kind]}　{len(arc.rows)}行" + (f"　{arc.chars:,}字" if arc.chars else "")]
    for r in arc.rows:
        names = "・".join(POINTS[p][0] for p in r["points"])
        out.append(f"  {tag(r['at'])}　{span(r) if arc.whole else ''}　{'■' * r.get('force', 0) or '－'}　{r['what']}" + (f"　【{names}】" if names else "") + (f"（理由：{r['why']}）" if "why" in r else ""))
    out += [f"  外した物：{POINTS[k][0] if k in POINTS else '山の高さ'}（理由：{v}）" for k, v in arc.skip.items()]
    out += ["", "■ 気になる所", *(f"  {f['title']}：{f['detail']}\n    → {f['fix']}" for f in result["findings"])] if result["findings"] else ["", "気になる所は無い"]
    out += ["", "■ 見ていないこと", *(f"  {x}" for x in result["unseen"])]
    return "\n".join(out)
