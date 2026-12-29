"""承認済みの出来事。追記だけで、書き換えは鎖の切れ目として見つかる。"""
from datetime import date
import json

from ..base import ZenithError, digest, ident, read_text, require, shape, text, whole
from .timeline import moment, place

OPS = ("accept", "adopt", "import", "retcon", "revoke")
START = "0" * 16


def check_changes(rows, where):
    require(isinstance(rows, list), f"{where}：changes は配列")
    for row in rows:
        require(isinstance(row, dict), f"{where}：changes の行がオブジェクトではない")
        kinds = [k for k in ("set", "know", "believe", "thread", "stock", "use") if k in row]
        require(len(kinds) == 1, f"{where}：changes の1行に、set・know・believe・thread・stock・use のどれか1つ")
        kind = kinds[0]
        if kind == "set":
            shape(row, "set to", "was why", where)
            require(row["to"] is None or type(row["to"]) in (str, int, bool), f"{where}：set.to は文字列・整数・真偽・null")
        elif kind == "know":
            shape(row, "know who", "how", where)
        elif kind == "believe":
            shape(row, "believe who as kind", "from", where)
        elif kind == "thread":
            shape(row, "thread act", "", where)
        elif kind == "stock":
            shape(row, "stock by", "", where)
            require(type(row["by"]) is int, f"{where}：stock.by は整数")
        else:
            shape(row, "use", "", where)
    return rows


class Journal:
    def __init__(self, path):
        self.path = path
        self.rows, self.broken = [], None
        tail = START
        lines = read_text(path).split("\n") if path.is_file() else []
        for n, line in enumerate((x for x in lines if x.strip()), 1):
            try:
                row = json.loads(line)
                shape(row, "n prev op id on", "at time branch changes draft why ids canon by note title check", f"journal.jsonl {n}行目")
                require(row["op"] in OPS, f"journal.jsonl {n}行目：知らない種類 {row['op']}")
            except (json.JSONDecodeError, ZenithError) as error:
                raise ZenithError(f"journal.jsonl {n}行目が読めない：{error}") from None
            if self.broken is None and (row["n"] != n or row["prev"] != tail):
                self.broken = n
            tail = digest(line)[:16]
            self.rows.append(row)
        self.tail = tail
        self._seen = {}

    def require_intact(self):
        require(self.broken is None, f"journal.jsonl は {self.broken}行目で鎖が切れている。手で書き換えた行を戻すまで、確定できない")

    def add(self, op, key, **data):
        """1行を足す。既存の行には触れない。"""
        self.require_intact()
        require(op in OPS, "知らない種類")
        ident(key)
        if "changes" in data:
            check_changes(data["changes"], key)
        if data.get("at") is not None:
            data["at"] = list(place(data["at"]))
        moment(data.get("time"))
        row = {"n": len(self.rows) + 1, "prev": self.tail, "op": op, "id": key, "on": date.today().isoformat(),
               **{k: v for k, v in data.items() if v is not None}}
        whole(row["n"], low=1)
        line = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
        text(line)
        with self.path.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(line + "\n")
        self.tail = digest(line)[:16]
        self.rows.append(row)
        return row

    def live(self, lineage):
        """分岐から見える出来事。同じ場面は最後の確定だけ、取り消したものは除く。"""
        return self.remember("live", lineage, lambda: self._live(lineage))

    def remember(self, what, lineage, make):
        """分岐ごとに1回だけ数える。行が増えたら数え直す。返した物は書き換えない。"""
        key = (what, *lineage.items())
        size, found = self._seen.get(key, (None, None))
        if size != len(self.rows):
            found = make()
            self._seen[key] = len(self.rows), found
        return found

    def _live(self, lineage):
        last = {}
        for row in self.rows:
            branch = row.get("branch", "main")
            if row["op"] == "adopt" or branch not in lineage or "at" not in row:
                if row["op"] == "revoke" and branch in lineage:
                    last.pop(row["id"], None)
                continue
            if lineage[branch] is not None and place(row["at"]) >= lineage[branch]:
                continue
            last.pop(row["id"], None)
            last[row["id"]] = row
        return sorted(last.values(), key=lambda r: (place(r["at"]), r["n"]))
