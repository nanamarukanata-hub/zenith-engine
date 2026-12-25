"""同じ4場面を、4通りの書き手に1回ずつ書かせる（開発用。実モデルを16回呼ぶ）。

    python3 evals/duel/write.py asks 1.7.0のスキルのフォルダ     指示書を作る。呼ばない
    python3 evals/duel/write.py run  1.7.0のスキルのフォルダ     指示書が asks.json と同じことを確かめてから書かせる

書き手：engine（Engine が出す票。小説は、会話の設計と執筆の2回）／notalk（会話の設計を外した Engine。小説だけ）
／plain（エンジンなし。依頼だけ）／old（zenith-novel 1.7.0。手順書、指された資料、その道具が出す指示書、依頼）
plain と old の依頼には、Engine の作品フォルダにある設定を全部書く。伏せる事実も、そのまま教える。
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "skills/zenith-engine/scripts"))
from zenith_engine.base import ZenithError, section  # noqa: E402
from zenith_engine.check.gap import planned  # noqa: E402
from zenith_engine.connect.models import claude  # noqa: E402
from zenith_engine.direct import talk, tickets  # noqa: E402
from zenith_engine.direct.extract import document, prose, script  # noqa: E402
from zenith_engine.store import View, Work  # noqa: E402

DOC = json.loads((HERE / "tasks.json").read_text(encoding="utf-8"))
MODEL, WRITE, TALK = "opus", "high", "medium"      # 力加減は connect/run.py の既定と同じ
PERSON = {"first": "一人称", "third": "三人称"}


def request(work, card):
    """作者が、エンジン無しで頼む時の依頼。中身は作品フォルダと同じで、減らしも足しもしない。"""
    game, c = work.config["form"] == "game", work.config
    low, high = card.get("length", c["length"])
    out = [f"『{c['title']}』の1場面を書いてください。{'ゲームの台本' if game else '小説'}です。", "", "## 文体と視点", f"{PERSON[c['person']]}。{c['style']}", "", "## 人物"]
    for who in card["cast"]:
        p = work.people[who]
        calls = "、".join(f"{work.name(t)}を「{w}」" for t, w in p.get("calls", {}).items())
        out.append(f"- {p['name']}（{p['role']}）" + "".join(f"\n  - {k}：{v}" for k, v in (
            ("一人称", "・".join(p.get("self", []))), ("話し方", p.get("voice")), ("呼び方", calls), ("欲しいもの", p.get("want")), ("越えない線", p.get("limit")), ("使わない言葉", "・".join(p.get("avoid", [])))) if v))
    out += ["", "## 設定", *(f"- {f['text']}" for f in work.facts.values() if "secret" not in f)]
    for f in work.facts.values():
        if "secret" in f:
            out += ["", "## この場面では明かさないこと", f"- {f['text']}　知っているのは{'・'.join(work.name(w) for w in f['known'])}だけ。読者にも、ほかの人物にも、まだ気づかせない。", f"- 代わりに、外から見えていること：{f['secret']['cover']}"]
    out += ["", f"## この場面（{card['time']}　{card['place']}）", f"- 狙い：{card['goal']}", f"- 前後で変わること：{card['turn']}", "- 起きること。この順に、すべて実際に行わせる。〔〕の語は本文に残す"]
    out += [f"  {n}. {work.name(b['who'])}：{b['do']}〔{b['mark']}〕" for n, b in enumerate(card["beats"], 1)]
    out += [f"- 終点：{card['stop']}" + (f"〔{card['stop_mark']}〕" if card.get("stop_mark") else "") + "　ここで終える。後を書かない", f"- 分量：{low}〜{high}字" + ("。画面に出る文と選択肢の合計" if game else "")]
    if not game:
        return "\n".join([*out, "", "## 出力の形", "本文だけを出す。見出し、前置き、説明、記号の飾りを付けない。地の文の段落は全角一字下げ。「で始まる段落は下げない。閉じ括弧の前に句点を置かない。"]) + "\n"
    ways = "、".join(f"`=> {x}`" for x in card["exits"])
    return "\n".join([*out, "", "## 出力の形", "次の記法の台本だけを出す。前置き、説明、囲みの記号を付けない。", "", section("scenario-format", "記法"), "",
                      f"- 最初の節は `== {card['id']}`。節を増やす時の ID は `{card['id']}_…`", f"- この場面の出口：{ways}", f"- 1枠は{work.config.get('box', 60)}字まで", "- 選択肢を分けても、起きることは、どの道でも行わせる"]) + "\n"


def v1_scene(work, card):
    """同じ中身を、1.7.0 の scene.json に写す。"""
    view, cast, chapter = View(work, card, planned(work, card["at"])), set(card["cast"]), card["at"][0]
    needs = {n for b in card["beats"] for n in b.get("needs", [])}
    return dict(schema=1, series=work.config["title"], branch="main", episode=chapter, confirmed=chapter - 1, strict=False, scope={"w": chapter}, pov=card["pov"],
                goal=f"{card['goal']}　{card['turn']}", stop=card["stop"], balance="balanced", style=f"{PERSON[work.config['person']]}。{work.config['style']}", length=card.get("length", work.config["length"]),
                avoid=[], required=sorted({"w/" + k for k in [*card.get("use", []), *needs]}),
                cast={w: dict(name=work.name(w), voice=f"{'・'.join(work.people[w].get('self', []))}。{work.people[w]['voice']}", aim=work.people[w]["want"], boundary=work.people[w]["limit"],
                              avoid=work.people[w].get("avoid", []), address={t: c for t, c in work.people[w].get("calls", {}).items() if t in cast}) for w in card["cast"]},
                sources={"A": dict(kind="official", origin="作者", locator="設定")},
                facts=[dict(id=f["id"], work="w", key=f["id"], **{"from": 0}, layer="canon", value=f["text"], refs=["A"], seal=f.get("secret", {}).get("words", []), known=f.get("known", ["*"])) for f in work.facts.values()],
                stock=dict(view.stock_before),
                beats=[dict(id=b["id"], actor=b["who"], action=b["do"], marker=b["mark"], after=b.get("after", []), requires=["w/" + n for n in b.get("needs", [])], spend={}) for b in card["beats"]])


def old(skill, work, card, names):
    with tempfile.TemporaryDirectory() as box:
        path = Path(box) / "scene.json"
        path.write_text(json.dumps(v1_scene(work, card), ensure_ascii=False), encoding="utf-8")
        run = subprocess.run([sys.executable, str(skill / "scripts/zenith.py"), "plan", str(path), "--format", "prompt"], capture_output=True, encoding="utf-8")
    assert run.returncode == 0, run.stderr
    parts = [f"<file path=\"{n}\">\n{(skill / n).read_text(encoding='utf-8').strip()}\n</file>" for n in ("SKILL.md", *(f"references/{x}.md" for x in names))]
    return "\n".join(["次のスキルに従って、最後の依頼に答えてください。道具とファイルは使えません。要る資料と、道具（plan）が出した指示書は、読み終えた物として下に置きます。", "", *parts, "",
                      "<plan>", run.stdout.strip(), "</plan>", "", "# 依頼", "", request(work, card)])


def desk(box, name):
    """作品の写し。会話の設計を保存しても、課題のほうは変わらない。"""
    shutil.copytree(HERE / "works" / name, Path(box) / name)
    return Work(Path(box) / name)


def asks(skill):
    """→ {課題.書き手: 指示書}。engine の小説は会話の設計の票で、執筆の票は、その返事が要る。"""
    out = {}
    for name, t in DOC["tasks"].items():
        work = Work(HERE / "works" / name)
        card = work.card(t["scene"])
        if work.config["form"] == "novel":
            out[f"{name}.talk"], out[f"{name}.notalk"] = tickets.talker(work, card), tickets.writer(work, card)
        else:
            out[f"{name}.engine"] = tickets.writer(work, card)
        out[f"{name}.plain"], out[f"{name}.old"] = request(work, card), old(skill, work, card, t["read"])
    return out


def sign(text):
    return dict(chars=len(text), sha256=hashlib.sha256(text.encode()).hexdigest())


def main(mode, skill):
    made, log = asks(Path(skill)), HERE / "asks.json"
    if mode == "asks":
        (HERE / "asks").mkdir(exist_ok=True)
        for key, text in made.items():
            if not key.endswith(".old"):    # 1.7.0 の資料は写さない。中身は tasks.json の版と、下の要約で決まる
                (HERE / "asks" / f"{key}.md").write_text(text, encoding="utf-8")
        log.write_text(json.dumps({k: sign(v) for k, v in made.items()}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return print(*(f"{k} {len(v)}字" for k, v in made.items()), sep="\n")
    assert json.loads(log.read_text(encoding="utf-8")) == {k: sign(v) for k, v in made.items()}, "指示書が、コミットした物と違う"
    raw, drafts = HERE / "raw", HERE / "drafts"
    raw.mkdir(exist_ok=True), drafts.mkdir(exist_ok=True)

    def ask(key, prompt, effort):
        target = raw / f"{key}.txt"
        if not target.exists():             # 途中で止まっても、同じ物を2度呼ばない
            start = time.time()
            got = claude(prompt, MODEL, effort)
            target.write_text(got["text"], encoding="utf-8")
            with (HERE / "calls.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(dict(call=key, model=MODEL, effort=effort, seconds=round(time.time() - start), out=got["out"], usd=round(got["cost"], 3)), ensure_ascii=False) + "\n")
        return target.read_text(encoding="utf-8")

    def one(key):
        name, arm = key.split(".")
        prompt, game = made[key], name in ("weatherflag", "wheelers")
        if arm == "talk":
            with tempfile.TemporaryDirectory() as box:
                work, arm = desk(box, name), "engine"
                card = work.card(DOC["tasks"][name]["scene"])
                doc = document(ask(key, prompt, TALK))
                for _ in range(talk.TRIES):         # 作り直しは頼まない。触れた所を外して、先へ進む
                    try:
                        talk.file(work, card, doc)
                    except ZenithError:
                        continue
                    break
                kept = talk.file(work, card, doc)
                (HERE / "asks" / f"{name}.talk.kept.json").write_text(json.dumps(dict(talk.show(work, card), 外した所=kept["外した所"]), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                prompt = tickets.writer(work, card)
            (HERE / "asks" / f"{name}.engine.md").write_text(prompt, encoding="utf-8")
        body = (script if game else prose)(ask(f"{name}.{arm}", prompt, WRITE))
        (drafts / f"{name}.{arm}.txt").write_text(body, encoding="utf-8")
        return f"{name}.{arm} {len(body)}字"

    with ThreadPoolExecutor(4) as pool:
        jobs = {k: pool.submit(one, k) for k in made}
    for key, job in jobs.items():
        print(key, job.exception() or job.result())


if __name__ == "__main__":
    main(*sys.argv[1:])
