"""本人に読んでもらう用紙を作る（開発用。呼ばない）。

    python3 evals/duel/paper.py 出力フォルダ

台本は、記法のままだと読みにくいので、どの書き手の稿も同じ決まりで読む形に直す。台詞、地の文、演出、選択肢は1字も変えない。
声や表情の指示は、どの稿でも省く。
"""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "skills/zenith-engine/scripts"))
from zenith_engine.judge import ballot  # noqa: E402
from zenith_engine.script import expr, parse  # noqa: E402
from zenith_engine.script.zs import everything  # noqa: E402

ORDER = ("weatherflag", "bathhouse", "wheelers", "ropeway")     # ゲームと小説を交互に
ARMS = ("engine", "notalk", "plain", "old")
NOTE = ("どの場面も、続き物の途中から始まります。2つは小説、2つはゲームの台本です。台本では、▶ が選択肢、その下の字下げが選んだ直後の反応、"
        "（　）が画面の動き、［　］が前に何を選んだかで変わる所、①②は分かれた先です。分かれ道は、全部の枝が並べて書いてあります。")
MARK = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"


def readable(source):
    """記法を、読む人の言葉に開く。節は番号に、印の条件は「何を選んだ時か」に直す。"""
    script = parse(source)
    mark = {node["id"]: MARK[n] if n < len(MARK) else f"（{n + 1}）" for n, node in enumerate(script["nodes"])}
    many, cause = len(script["nodes"]) > 1, {}
    for _, row in everything(script):
        if row["k"] == "option":
            for r in row["rows"]:
                if r["k"] == "set":
                    cause.setdefault(r["name"], []).append(row["text"])

    def when(cond):
        names = [n for n in cause if n in expr.text(cond)]
        text = "、".join(f"「{'」か「'.join(dict.fromkeys(cause[n]))}」" for n in names)
        return f"{'選んでいない時' if '!' in expr.text(cond) else '選んだ時'}：{text}" if names else expr.text(cond)

    def rows(items, pad, after=None):
        out = []
        for r in items:
            kind = r["k"]
            if kind == "say":
                out.append(f"{pad}{r['who']}「{r['text']}」")
            elif kind == "tell":
                out.append(pad + r["text"])
            elif kind == "stage":
                out.append(f"{pad}（{r['text']}）")
            elif kind == "pick":
                for o in r["options"]:
                    out += ["", f"{pad}▶ {o['text']}" + (f"［{when(o['if'])}］" if "if" in o else ""), *rows(o["rows"], pad + "　")]
                out.append("")
            elif kind == "when":
                for arm in r["arms"]:
                    out += [f"{pad}［{when(arm['if']) if 'if' in arm else 'それ以外'}］", *rows(arm["rows"], pad + "　")]
            elif kind == "jump" and r["to"] != after:
                out.append(f"{pad}→ {mark.get(r['to'], '次の場面')}へ")
            elif kind == "end":
                out.append(f"{pad}〔終わり：{r['name']}〕")
        return out

    out = []
    for n, node in enumerate(script["nodes"]):
        head = "　".join(x for x in (mark[node["id"]] if many else "", node.get("place"), node.get("time")) if x)
        after = script["nodes"][n + 1]["id"] if n + 1 < len(script["nodes"]) else None
        out += [f"【{head}】", *rows(node["rows"], "", after), ""] if head else [*rows(node["rows"], "", after), ""]
    text = "\n".join(line.rstrip() for line in out)
    while "\n\n\n" in text:
        text = text.replace("\n\n\n", "\n\n")
    return text.strip("\n") + "\n"


def plain(source):
    """小説は、段落ごとに空行を挟む稿と挟まない稿があるので、そろえる。言葉は変えない。"""
    rows = source.strip("\n").split("\n")
    blank = sum(not r.strip() for r in rows)
    return "\n".join(r for r in rows if r.strip()) + "\n" if blank * 3 > len(rows) else source


def main(folder):
    folder = Path(folder)
    (folder / "稿").mkdir(parents=True, exist_ok=True)
    kinds, sets = json.loads((HERE / "tasks.json").read_text(encoding="utf-8"))["tasks"], []
    for name in ORDER:
        sets.append([])
        for arm in ARMS:
            source = HERE / "drafts" / f"{name}.{arm}.txt"
            if source.exists():
                body = source.read_text(encoding="utf-8")
                target = folder / "稿" / source.name
                target.write_text((readable if kinds[name]["kind"].startswith("ゲーム") else plain)(body), encoding="utf-8")
                sets[-1].append(target)
    print(json.dumps(ballot.make(folder, sets, "4つの場面", NOTE), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:])
