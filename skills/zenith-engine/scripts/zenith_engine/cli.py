"""ZENITH Engine のコマンド。作品フォルダの中で実行する（別の場所からは --work）。"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

from . import __version__
from .base import ZenithError, load, parse_json, read_text, require, write_text
from .show import pretty

COMMANDS = {}


def command(name, help_, *options):
    """コマンドを1つ登録する。options は add_argument へそのまま渡す。"""
    def register(run):
        COMMANDS[name] = (help_, options, run)
        return run
    return register


def opt(*names, **kw):
    return names, kw


def work_of(a):
    from .store import Work, find
    return Work(find(a.work or "."))


def near(a):
    """作品フォルダの中なら、その作品。外なら None。作品の中で zenith.json が読めない時は、時点の上限を黙って落とさず、止まる。"""
    from .store import Work, find
    try:
        root = find(a.work or ".")
    except ZenithError:
        require(not a.work, f"{a.work}：作品フォルダではない")
        return None
    return Work(root)


def corpus(files, work):
    """渡された台詞集。作品の中では、zenith.json の clocks に書いた時点までに絞る。"""
    from .recall.lines import Lines
    found = Lines.read(*files)
    return found.until(work.config.get("clocks", {}), work.config["title"]) if work else found


# --- 作品 -------------------------------------------------------------------
@command("new", "作品フォルダを作る", opt("folder"), opt("--title", required=True),
         opt("--person", choices=["first", "third", "second", "free"]), opt("--style"), opt("--length", type=int, nargs=2, metavar=("下限", "上限")),
         opt("--commercial", action="store_true", help="商用。許諾の記録が無い素材を、出稿の前に止める"),
         opt("--derivative", action="store_true", help="二次創作"))
def new(a):
    from .store import create
    root = create(a.folder, a.title, person=a.person, style=a.style, length=a.length,
                  commercial=a.commercial or None, derivative=a.derivative or None)
    return dict(root=str(root), next="canon/ は空。人物と事実の案を plan/proposals/ に置き、作者が `zenith adopt` で採用する")


@command("status", "いまどこまで進んだか、次に何をするか")
def status(a):
    from .direct.flow import overview
    return overview(work_of(a))


@command("state", "ある位置の直前の状態。誰が何を知り、何がどこにあるか", opt("--at", help="3.2 のように章.場面。省くと最新"),
         opt("--who", help="人物ID。reader で読者"), opt("--branch"))
def state(a):
    from .store import fold
    work = work_of(a)
    s = fold(work, a.at, branch=a.branch)
    people = [a.who] if a.who else list(work.people)
    require(a.who in (None, "reader", *work.people), f"人物 {a.who} がいない")
    out = dict(at="最新" if a.at is None else a.at)
    if a.who == "reader" or not a.who:
        out["読者が知ること"] = [work.facts[k]["text"] for k, v in s.reader.items() if v["at"] or a.who]
        if s.beliefs.get("reader"):
            out["読者の思い込み"] = [v["as"] for v in s.beliefs["reader"].values()]
        people = [p for p in people if p != "reader"]
    for who in people:
        learned = {k: v for k, v in s.knows[who].items() if work.facts[k].get("known", ["*"]) != ["*"] or v["at"]}
        out[work.name(who)] = dict(状態=s.of(who), 知っていること=[work.facts[k]["text"] for k in learned])
        if s.beliefs.get(who):
            out[work.name(who)]["思い込み"] = [f"{v['as']}（本当は：{work.facts[k]['text']}）" for k, v in s.beliefs[who].items()]
    if not a.who:
        out["残り"] = {work.stock[k]["name"]: n for k, n in s.stock.items()}
        out["食い違い"] = s.issues
    return out


@command("accept", "稿を確定し、場面の変化を記録する（作者の承認が要る）", opt("scene"), opt("--file", help="作者が直した稿。省くと最新の稿"),
         opt("--by", choices=["ai", "human", "both"], help="本文を書いたのは誰か"), opt("--force", metavar="理由", help="残った誤りを、意図した例外として通す"))
def accept(a):
    from .store.commit import accept as run
    return run(work_of(a), a.scene, a.file, a.by, a.force)


@command("adopt", "提案を正本へ移す（作者の承認が要る）", opt("file", nargs="?"), opt("--replace", action="store_true", help="同じIDの行を置き換える"),
         opt("--seal", action="store_true", help="作者が canon/ を直接直した状態を、承認済みとして残す"))
def adopt(a):
    from .store.commit import adopt as run, seal
    work = work_of(a)
    if a.seal:
        return seal(work)
    require(a.file, "提案のファイルを指定する")
    return run(work, a.file, a.replace)


@command("revoke", "確定を取り消す（作者の承認が要る）", opt("scene"), opt("--why", required=True))
def revoke(a):
    from .store.commit import revoke as run
    return run(work_of(a), a.scene, a.why)


@command("retcon", "後付けの設定変更を、理由と一緒に残す（作者の承認が要る）", opt("id"), opt("--at", required=True),
         opt("--changes", required=True, help="変化の配列を書いた JSON ファイル"), opt("--why", required=True))
def retcon(a):
    from .store.commit import retcon as run
    return run(work_of(a), a.id, a.at, load(a.changes), a.why)


@command("threads", "伏線・約束・問いの返し忘れ", opt("--gap", type=int, default=5, help="触れない章がこれを超えたら知らせる"),
         opt("--complete", action="store_true", help="完結した作品として調べる"))
def threads(a):
    from .store.threads import audit
    work = work_of(a)
    result = audit(work, gap=a.gap, complete=a.complete)
    memory = {f"{k}　{work.threads[k]['text']}": f"{'●' * n}{'○' * (5 - n)}　{f'約{gone:,}字前' if gone else '読んだばかり'}" for k, (n, gone) in result.pop("memory").items()}
    return dict(result, 読者の記憶=memory or "なし", errors=[f for f in result["findings"] if f["severity"] == "error"])


@command("habit", "話をまたぐ癖の台帳：終わり方、書き出し、比喩、しぐさ、言い回し", opt("files", nargs="*", help="本文を、読む順に。省くと作品の全場面（habits に書いた前作も含む）"))
def habit(a):
    from .check import habit as habits
    if a.files:
        rows = habits.files_of(a.files)
    else:
        work = work_of(a)
        rows = [*habits.others(work), *habits.scenes(work)]
    require(len(rows) >= 2, "2場面以上の本文が要る")
    found = [f"{t.name}：{habits.make(rule)['title']}。{quote[-30:]}　{detail}" for n, t in enumerate(rows) for rule, _, quote, detail in habits.compare(t, rows[:n])]
    return dict(habits.ledger(rows), 続けて読むと気になる所=found[-30:] or "なし")


# --- 工程 -------------------------------------------------------------------
@command("next", "次の役の作業票を机（desk/）に置く", opt("--ahead", type=int, default=0, help="確定を待たずに、先の場面の票もいくつ出すか"),
         opt("--brief", action="store_true", help="票を置かず、次の一手だけを見る"), opt("--print", action="store_true", dest="show", help="票の全文を画面に出す"))
def next_(a):
    from .direct import desk, flow
    work = work_of(a)
    moves = flow.moves(work, a.ahead)
    if a.show:
        return flow.ticket(work, moves[0]) or pretty(moves[0])
    out = moves if a.brief else [desk.lay(work, m) for m in moves if m["role"] != "author"] or moves
    return out[0] if len(out) == 1 else out


@command("take", "机に置かれた返事を受け取り、検査して保存する")
def take(a):
    from .direct import desk, flow
    root = work_of(a).root
    done = desk.take(root)
    require(done, "机に返事が無い（desk/ の票と同じ名前で、.answer.txt か .answer.json を置く）")
    from .store import Work
    return dict(taken=done, next=flow.step(Work(root)))


@command("learn", "作者の直しから、規則の候補を作る", opt("--least", type=int, default=2, help="何場面でそろったら候補にするか"))
def learn(a):
    from .direct.learn import study
    return study(work_of(a), a.least)


@command("mcp", "MCP サーバーとして待ち受ける（標準入出力）")
def mcp(a):
    from .connect.mcp import serve
    serve(a.work or ".")


@command("keep", "本文で新しく決まった事実を、正本への提案にする", opt("scene"), opt("picks", nargs="*", type=int, help="番号。省くと一覧"))
def keep(a):
    from .direct.flow import grown, keep as run
    work = work_of(a)
    return run(work, a.scene, a.picks) if a.picks else dict(scene=a.scene, 候補=[f"{r['n']}　{r['text']}　〔{r['quote']}〕" for r in grown(work, a.scene)] or "なし")


@command("ticket", "役と場面を選んで、作業票を出す", opt("role", choices=["writer", "reviser", "verifier", "reader", "architect"]), opt("scene", nargs="?"))
def ticket(a):
    from .direct import flow, tickets
    work = work_of(a)
    if a.role == "architect":
        require(a.scene in (None, "arc", "card", "people"), "設計の票は arc（構成）・people（人物と事実）・card（場面カード）")
        return tickets.architect(work, a.scene or ("card" if work.people else "people"))
    require(a.scene, "場面のIDが要る")
    return flow.make(work, a.role, a.scene)


@command("put", "稿を足す。前の稿は消さない", opt("scene"), opt("file"))
def put(a):
    from .direct.extract import prose
    from .store.commit import put as run
    work = work_of(a)
    path = run(work, a.scene, prose(read_text(a.file)))
    return dict(check(argparse.Namespace(work=a.work, scene=a.scene, file=None, all=False, json=a.json)), draft=path.name)


@command("check", "稿を検査する。ファイルだけを渡せば、作品が無くても文体と表記を見る", opt("scene", nargs="?"), opt("--file"),
         opt("--all", action="store_true", help="参考の指摘も出す"))
def check(a):
    from .check import ASIDE, style
    from .lang import Page
    if a.file and not a.scene:
        page = Page(read_text(a.file))
        found = [dict(f, line=page.line(f["at"])) for f in style.check(page)]
        result, unseen = dict(file=a.file, chars=len(page.body.strip())), ["作品の外なので、文体と表記だけを見た。秘密、約束した行動、人物の知識、話し方は見ていない", ASIDE]
    else:
        from .check import inspect
        from .store.commit import drafts
        require(a.scene, "場面のIDか --file が要る")
        work = work_of(a)
        past = drafts(work, a.scene)
        require(a.file or past, f"{a.scene} の稿が無い")
        body = read_text(a.file or past[-1])
        report = inspect(work, work.card(a.scene), body)
        found, unseen, result = report["findings"], report["unseen"], dict(scene=a.scene, draft=str(a.file or past[-1].name), chars=report["chars"])
        if len(past) > 1 and not a.file:
            before = inspect(work, work.card(a.scene), read_text(past[-2]))["counts"]
            result["change"] = {"直す前": past[-2].name, "誤り": [before["error"], report["counts"]["error"]], "警告": [before["warn"], report["counts"]["warn"]]}
    keep = [f for f in found if a.all or f["severity"] != "note"]
    show = lambda f: dict(line=f["line"], rule=f["rule"], what=f["title"], quote=f["quote"], detail=f["detail"], fix=f["fix"])  # noqa: E731
    return dict(result, errors=[show(f) for f in keep if f["severity"] == "error"], warnings=[show(f) for f in keep if f["severity"] != "error"], unseen=unseen)


@command("verify", "確かめる役の答えを、正本と突き合わせる", opt("scene"), opt("file"))
def verify(a):
    from .check import claims
    from .direct.flow import answers
    from .store.commit import drafts
    work = work_of(a)
    past = drafts(work, a.scene)
    require(past, f"{a.scene} の稿が無い")
    result = claims.file(work, work.card(a.scene), read_text(past[-1]), answers(a.file))
    line = lambda f: dict(rule=f["rule"], what=f["title"], quote=f["quote"], detail=f["detail"], fix=f["fix"])  # noqa: E731
    return dict(scene=a.scene, status=result["status"], errors=[line(f) for f in result["findings"] if f["severity"] == "error"],
                warnings=[line(f) for f in result["findings"] if f["severity"] != "error"])


@command("patch", "段落の直しを当てる。悪くなる直しは捨てる", opt("scene"), opt("file"), opt("--allow", action="append", default=[], help="新しく出てよい語"))
def patch(a):
    from .direct.flow import answers, patch as run
    return run(work_of(a), a.scene, answers(a.file), a.allow)


@command("read", "初読の感想を残し、真相を言い当てられていないかを見る", opt("scene"), opt("file"))
def read(a):
    from .direct.flow import answers, impressions
    return impressions(work_of(a), a.scene, answers(a.file))


@command("gap", "情報差の地図。誰が何を知らないかと、動かない場面")
def gap(a):
    from .check.gap import chart, table
    work = work_of(a)
    result = chart(work)
    return result if a.json else table(work, result)


@command("arc", "構成。書く前の計画（arc.json）で、節目の抜けと位置、山の高さ、同じ強さの続きを見る", opt("file", nargs="?", help="ほかの巻の計画。省くと arc.json"),
         opt("--new", action="store_true", help="ひな形を置く"))
def arc(a):
    from .base import save
    from .check.arc import NAME, SAMPLE, Arc, inspect, table
    work = work_of(a)
    if a.new:
        path = Path(a.file) if a.file else work.root / NAME
        require(not path.exists(), f"{path.name} は、もうある")
        save(path, SAMPLE)
        return dict(file=str(path), next="中身を書き替えて `zenith arc`。書き方は guide/planning.md の「構成」。設計役に案を出させるなら `zenith ticket architect arc`")
    plan = Arc(work, Path(a.file) if a.file else None)
    result = inspect(plan)
    return dict(kind=plan.kind, chars=plan.chars, **result) if a.json else table(plan, result)


@command("alibi", "時間割。誰がいつどこにいたか。移動が間に合うか、証言が事実と合うか、嘘と思い込みが解けるか")
def alibi(a):
    from .check.alibi import report, table
    result = report(work_of(a))
    return result if a.json else table(result)


@command("tidy", "表記だけを、機械で確実に直せるところまで直す", opt("file"), opt("--write", action="store_true", help="ファイルへ書き戻す"))
def tidy(a):
    from .check.style import tidy as run
    body = run(read_text(a.file))
    if a.write:
        write_text(a.file, body)
        return dict(file=a.file, written=True)
    return body


@command("humanize", "AIらしい型が並んだ稿を直す。省くと直す役への作業票、--apply で直しを確かめて当てる。台詞、名前、数、終わり方は変えない", opt("draft", help="稿のファイルか、作品の中なら場面のID"),
         opt("--apply", metavar="直し.json", help="票への返事"), opt("--like", help="同じ書き手の文章。調子を合わせる見本"), opt("--keep", nargs="+", default=[], help="必ず残す語"), opt("--out", help="直した稿の置き場所。省くと、元の名前に .humanized を付ける"))
def humanize(a):
    from .direct import humanize as run
    from .direct.flow import answers
    from .store.commit import drafts, put
    work = near(a)
    scene = work and a.draft in work.cards
    if scene:
        past = drafts(work, a.draft)
        require(past, f"{a.draft} の稿が無い")
        source, card = past[-1], work.card(a.draft)
        keep = [*a.keep, *(n for who in work.people for n in work.names(who))]
    else:
        source, work, card, keep = Path(a.draft), None, None, a.keep
        require(source.is_file(), f"{a.draft}：稿のファイルが無い" + ("か、その場面が無い" if near(a) else ""))
    body = read_text(source)
    if not a.apply:
        return run.ticket(body, read_text(a.like) if a.like else "", a.draft if scene else source.stem)
    after, done, refused = run.apply(body, answers(a.apply), keep, work, card)
    if done and scene:
        saved = put(work, a.draft, after).name
    elif done:
        saved = str(a.out or source.with_name(f"{source.stem}.humanized{source.suffix}"))
        require(Path(saved).resolve() != source.resolve(), "元の稿には上書きしない。--out を別の名前にする")
        write_text(saved, after)
    return dict(元の稿=source.name, 直した稿=saved if done else None, 当てた直し=done, 捨てた直し=refused, **({} if done or refused else {"結果": "直す所なし"}))


@command("manga", "小説の本文から、漫画のネームを作る。省くとネームを切る役への作業票、--apply で返事を検査し、コマとフキダシの置き場所を決めて書き出す（OMNY と、見開きで見る HTML）",
         opt("draft", help="本文のファイルか、作品の中なら場面のID"), opt("--pages", type=int, help="頁数。省くと、長さから目安を出す"), opt("--apply", metavar="返事.json", help="票への返事"),
         opt("--out", help="書き出す先。省くと、本文の隣か、作品の plan/manga"))
def manga(a):
    from .direct.flow import answers
    from .manga import check, out, ticket
    from .manga.book import read
    from .store.commit import drafts
    work, card = near(a), None
    if work and a.draft in work.cards:
        past = drafts(work, a.draft)
        require(past, f"{a.draft} の稿が無い")
        source, card, stem = read_text(past[-1]), work.card(a.draft), a.draft
        base = work.root / "plan" / "manga"
    else:
        path, work = Path(a.draft), None
        require(path.is_file(), f"{a.draft}：本文のファイルが無い" + ("か、その場面が無い" if near(a) else ""))
        source, stem, base = read_text(path), path.stem, path.parent
    require(a.pages is None or 1 <= a.pages <= 200, "--pages は1〜200")
    if not a.apply:
        return ticket.write(source, a.pages, work, card)
    doc = answers(a.apply)
    found, laid = check.report(doc, source, work, card)
    pages = read(doc)
    show = [{k: f[k] for k in ("where", "severity", "title", "quote", "detail", "fix") if f[k]} for f in found]
    if laid is None or any(f["rule"] == "age_gate" for f in found):
        return dict(errors=show, next="返事を直して、もう一度 --apply")
    title, base = str(doc.get("title") or stem), Path(a.out) if a.out else base
    files = {f"{stem}.omny.yaml": out.omny(title, pages, laid), f"{stem}.name.html": out.html(title, pages, laid, found)}
    for name, text in files.items():
        write_text(base / name, text)
    return dict(files=[str(base / name) for name in files], 頁=len(pages), コマ=sum(map(len, pages)), 読み直す所=show or "なし")


@command("run", "自走。次の役を順に呼ぶ。確定はしない", opt("--max-calls", type=int, required=True, help="モデルを呼ぶ回数の上限"),
         opt("--via", choices=["claude", "local", "command"], default="claude"), opt("--model"), opt("--effort"), opt("--url", help="--via local の宛先"),
         opt("--command", help="--via command で動かすコマンド"), opt("--ahead", type=int, default=0, help="確定を待たずに、先の場面をいくつ書くか"),
         opt("--plan", action="store_true", help="場面カードも作らせる"), opt("--roles", help="役ごとの model・effort を書いた JSON"))
def run_(a):
    from .connect.run import run
    from .store import find
    options = {k: v for k, v in (("model", a.model), ("effort", a.effort), ("url", a.url), ("line", a.command)) if v}
    return run(find(a.work or "."), a.max_calls, a.via, a.ahead, load(a.roles) if a.roles else None, a.plan,
               log=lambda m: print(m, file=sys.stderr), **options)


# --- 探す -------------------------------------------------------------------
@command("recall", "設定を探す。言い回しが違っても引ける", opt("query"), opt("--limit", type=int, default=10),
         opt("--who", help="この人物が知っていることだけ"), opt("--at", help="この位置の時点で"))
def recall(a):
    from .recall.index import of_work
    from .store import fold, place
    from .store.view import resolve
    work = work_of(a)
    require(a.who in (None, *work.people), f"人物 {a.who} がいない")
    only = None
    if a.at or a.who:
        state = fold(work, a.at)
        only = set(resolve(work, place(a.at) if a.at else (10**8, 0))[0])
        if a.who:
            only &= set(state.knows[a.who])
    found = of_work(work, only).search(a.query, a.limit)
    return dict(query=a.query, found=[dict(id=k, score=s, text=work.facts[k]["text"], secret="secret" in work.facts[k]) for k, s in found])


@command("lines", "台詞集を探す", opt("query", nargs="?", default=""), opt("--who", default=""),
         opt("--title", default="", help="作品名"), opt("--scene", default=""), opt("--limit", type=int, default=20),
         opt("--file", action="append", help="台詞集の JSONL。省くと作品の lines/"), opt("--people", action="store_true", help="話者の一覧"),
         opt("--web", action="store_true", help="手元の RustXNG の結果を、別枠で添える。台詞の根拠にはしない"))
def lines(a):
    from .recall.lines import corpora
    store = corpus(a.file, near(a)) if a.file else corpora(work_of(a))
    more = {}
    if a.web and a.query:
        from .connect import web
        rows, note = web.search(a.query, a.limit)
        more = dict(web=rows, 注意=note)
    return dict(dict(people=store.people()) if a.people else dict(found=store.search(a.query, a.who, a.title, a.scene, a.limit)), **({"時点": store.notes} if store.notes else {}), **more)


@command("serve", "手元のサーバー：台詞の検索、声、辻褄を HTTP で返す。127.0.0.1 だけで待つ",
         opt("--port", type=int, help="省くと環境変数 ZENITH_ENGINE_PORT か 18081"), opt("--corpus", help="台詞集（.jsonl）のフォルダ。省くと、いまいる作品（か --work）の lines/、作品の外なら環境変数 ZENITH_ENGINE_CORPUS か ./corpus"))
def serve(a):
    from .connect import serve as server
    require(not (a.corpus and a.work), "--corpus と --work は、どちらか1つ")
    server.run(a.port, a.corpus, None if a.corpus else near(a))


@command("voice", "声：profile 話し方を数える、pack 場面に合う見本を束ねる、match 書いた台詞を突き合わせる、gather 資料から台詞集を作る",
         opt("do", choices=["profile", "pack", "match", "gather"]), opt("paths", nargs="*", metavar="ファイル", help="match は書いた台詞、gather は資料。gather で省くと確定稿"),
         opt("--who", action="append", default=[], help="人物の名前か ID。pack では、場面に出る人数だけ書く"), opt("--scene", default="", help="どんな場面か"),
         opt("--mood", default="", help="様子。怒り、強がり、など"), opt("--count", type=int, default=8, help="見本の数"),
         opt("--file", action="append", help="台詞集の JSONL。省くと作品の lines/"), opt("--name", action="append", default=[], help="gather 用。名前=ID"),
         opt("--title", default="", help="gather 用。作品名"), opt("--at", default="", metavar="時点", help="gather 用。時点の書かれていない台詞に付ける。「第3話」"),
         opt("--out", help="書き出し先"))
def voice_(a):
    from .voice import book as books, gather as sources, match as matches, pack as packs
    names = {}
    for pair in a.name:
        word, _, who = pair.partition("=")
        names.setdefault(who or word, []).append(word)
    work = near(a)
    if work:
        names = {**{w: work.names(w) for w in work.people}, **names}
    if a.do == "gather":
        require(a.paths or work, "資料のファイルを書くか、作品フォルダの中で動かす")
        require(a.paths or not a.at, "--at は、資料のファイルを渡す時だけ使う。確定稿の時点は、カードから付く")
        rows, unknown, report = sources.gather(a.paths, names, a.title, a.scene, a.at) if a.paths else (sources.accepted(work), [], [])
        require(a.out or work, "--out に、書き出し先を書く")
        out = Path(a.out) if a.out else work.root / "lines" / (f"{a.title or Path(a.paths[0]).stem}.jsonl" if a.paths else "accepted.jsonl")
        require(not (a.paths and out.exists()), f"{out} がもうある。--out で別の名前にする")
        if rows:
            write_text(out, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        left = out.with_name(out.stem + ".話者不明.tsv")
        if unknown:
            write_text(left, sources.ask(sources.suggest(unknown, books.Book(rows))))
        people = Counter(r["character"] for r in rows)
        undated = sum(r["work"] in (work.config.get("clocks", {}) if work else {}) and not r.get("at") for r in rows)
        return dict(書き出し=str(out) if rows else None, 台詞=len(rows), 人物="、".join(f"{w} {n}" for w, n in people.most_common(20)), 資料=report,
                    **({"時点なし": f"{undated}行。clocks に上限がある作品なので、見本に出ない。`--at 第3話` を付けて作り直す"} if undated else {}),
                    **({"話者不明": len(unknown), "続き": f"{left} の「話者」を埋めて、`zenith voice gather {left}` で読み直す"} if unknown else {}))
    from .recall.lines import corpora
    store = corpus(a.file, work) if a.file else None
    book = books.make(store, names) if a.file else books.of(work) if work else None
    if not (book and book.by) and work:
        notes = (store or corpora(work, need=False)).notes
        require(not notes, "使える台詞が無い。" + "。".join(notes))
    require(book, "台詞集が無い。`--file 台詞集.jsonl` を渡すか、作品フォルダで `zenith voice gather` を動かす")
    who = [book.find(w) for w in a.who]
    if a.do == "profile":
        require(len(who) == 1, "--who に、人物を1人書く")
        return packs.report(book, who[0])
    if a.do == "pack":
        made = packs.bundle(book, who, a.scene, a.mood, a.count)
        if a.out:
            write_text(a.out, made)
        return dict(書き出し=a.out, 字数=len(made)) if a.out else made
    require(a.paths, "突き合わせる台詞のファイルを書く。「名前「台詞」」の形なら、どれでも読める")
    return matches.said(book, a.paths, names)


@command("dig", "取材：new 知りたいことを決める、find 手元の検索で探す、get 頁を原文で残す、add 手元の資料を入れる、ask 書き抜く票、keep 返事を原文と照合、leads 次にたどる先、none 空振りを残す、status 足りているか、pack 場面へ渡す",
         opt("do", choices=["new", "find", "get", "add", "ask", "keep", "leads", "none", "status", "pack"]),
         opt("topic", nargs="?", metavar="題", help="作品の中では research/ の下の名前、外ではフォルダ。status と pack は、省くと全部"),
         opt("rest", nargs="*", metavar="中身", help="find と none は言葉、get は URL、add はファイル、keep は返事の JSON"),
         opt("--ask", help="new で、知りたいこと"), opt("--point", action="append", default=[], help="new では論点の文（何度でも。省くと物語のための6つ）、ask では論点のID"),
         opt("--origin", help="get・add で、その頁が元にしている資料の URL"), opt("--date", help="get・add で、書かれた日"), opt("--url", help="add で、元の場所"), opt("--why", default="", help="none で、何が無かったか"),
         opt("--scene", default="", help="pack で、どんな場面か"), opt("--count", type=int, help="出す数"), opt("--room", type=int, default=9000, help="ask で、載せる原文の字数"),
         opt("--full", action="store_true", help="pack で、原文と URL も出す"), opt("--out", help="書き出し先"))
def dig_(a):
    from .dig import book, ticket
    from .lang.lexicon import Lexicon
    work = near(a)
    lexicon = Lexicon(work.words) if work else None
    if not a.topic:
        require(a.do in ("status", "pack") and work, "題を書く")
        digs = book.every(work)
        require(digs, "取材がまだ無い。`zenith dig new 題 --ask 知りたいこと` で始める")
        return {d.ask["title"]: d.advice() for d in digs} if a.do == "status" else ticket.bundle(digs, a.scene, a.count or 12, a.full, lexicon)
    root = book.home(a.topic, work)
    if a.do == "new":
        require(a.ask, "--ask に、知りたいことを書く")
        made = book.start(root, a.ask, a.point, work)
        return dict(置き場所=str(root), 論点={p["id"]: p["text"] for p in made.ask["points"]}, 次=made.advice())
    dig = book.Dig(root, work)
    if a.do == "find":
        from .connect import web
        require(a.rest, "探す言葉を書く")
        rows, note = web.search(" ".join(a.rest), a.count or 10)
        dig.add_log(dict(do="find", words=" ".join(a.rest), hits=len(rows)))
        return dict(見つかった頁=[dict(r, **({"もうある": dig.has(r["url"])} if dig.has(r["url"]) else {})) for r in rows] or "なし", **({} if rows else dict(注意=note, 次="使っている AI の検索で探し、URL を `zenith dig get` へ渡す")))
    if a.do in ("get", "add"):
        return dug(a, dig)
    if a.do == "ask":
        require(dig.sources, dig.advice())
        made = ticket.sheet(dig, lexicon, a.room, a.point[0] if a.point else None)
        if a.out:
            write_text(a.out, made)
        return dict(書き出し=a.out, 字数=len(made)) if a.out else made
    if a.do == "keep":
        from .direct.extract import document
        require(len(a.rest) == 1, "返事の JSON を1つ書く")
        doc = document(read_text(a.rest[0]))
        require(isinstance(doc, dict) and isinstance(doc.get("notes"), list), "notes の配列が要る")
        new, bad = dig.keep(doc["notes"])
        return dict(残した書き抜き=new, **(dict(errors=bad) if bad else {}), 次="errors の分だけを直して、もう一度 keep" if bad else dig.advice())
    if a.do == "leads":
        return dict(次にたどる先=ticket.leads(dig, lexicon, a.count or 10) or "なし。言葉を変えて探す")
    if a.do == "none":
        require(a.rest, "空振りだった言葉を書く")
        dig.add_log(dict(do="none", words=" ".join(a.rest), why=a.why))
        return dict(残した空振り=sum(r["do"] == "none" for r in dig.log), 次=dig.advice())
    if a.do == "pack":
        made = ticket.bundle([dig], a.scene, a.count or 12, a.full, lexicon)
        if a.out:
            write_text(a.out, made)
        return dict(書き出し=a.out, 字数=len(made)) if a.out else made
    kin, tally = dig.families(), dig.tally()
    return dict(知りたいこと=dig.ask["ask"], 論点={f"{p['id']} {p['text']}": (f"書き抜き{n}、根拠{k}系統" + (f"、食い違い{c}" if c else "") if n else "空") for p in dig.ask["points"] for n, k, c in [tally[p["id"]]]},
                資料=[f"{s['id']} {s['title']}（{s.get('date') or '日付なし'}、{s['chars']}字）" + (f"　{kin[s['id']]} と同じ系統" if kin[s["id"]] != s["id"] else "") for s in dig.sources] or "なし",
                空振り=[f"{r['words']}" + (f"：{r['why']}" if r.get("why") else "") for r in dig.log if r["do"] == "none"] or "なし", 次=dig.advice())


def dug(a, dig):
    """get と add。取れた頁だけを残し、取れなかった頁は、わけと一緒に返す。"""
    from .dig import net, page
    require(a.rest, "URL を書く" if a.do == "get" else "ファイルを書く")
    require(len(a.rest) == 1 or not (a.origin or a.date or a.url), "--origin・--date・--url は、1つずつ入れる時に使う")
    made, lost, had = [], [], []
    if a.do == "get":
        had = [f"{url}：もうある（{dig.has(url)}）" for url in a.rest if dig.has(url)]

        def take(url):
            body, kind, at = net.fetch(url)
            return at, page.convert(body, kind, at)
        found = net.fetch_all([u for u in a.rest if not dig.has(u)], take)
    else:
        found = []
        for name in a.rest:
            path = Path(name)
            require(path.is_file() and path.stat().st_size <= net.LIMIT, f"{name}：読めるファイルが無いか、大きすぎる")
            found.append((a.url or f"file:{path.name}", (a.url or f"file:{path.name}", dict(page.convert(path.read_bytes(), "text/html" if path.suffix.lower() in (".html", ".htm") else "text/plain", a.url or "", 1)))))
    for asked, got in found:
        try:
            if isinstance(got, ZenithError):
                raise got
            key = dig.put(got[0], got[1], asked, a.origin, a.date)
            made.append(f"{key} {got[1]['title']}（{got[1]['date'] or '日付なし'}、{len(got[1]['text'])}字、リンク{len(got[1]['links'])}）")
        except ZenithError as error:
            lost.append(f"{asked}　{error}")
            dig.add_log(dict(do="lost", url=asked, why=str(error)))
    require(made or had or not lost, "1つも取れなかった：" + "／".join(lost))
    return dict(残した資料=made or "なし", **(dict(もうある頁=had) if had else {}), **(dict(取れなかった頁=lost) if lost else {}), 次=dig.advice())


@command("lore", "作品知識：gather 原作の表を読み込む、pack 場面に要る分を束ねる、check 稿と突き合わせる、audit 資料どうしの食い違い、find 言葉で引く",
         opt("do", choices=["gather", "pack", "check", "audit", "find"]), opt("paths", nargs="*", metavar="ファイル", help="gather は資料（CSV・TSV・JSON・YAML・Markdown の表）、check は稿、find は探す言葉"),
         opt("--file", action="append", help="使う資料。読み込み済みの JSONL でも、元の表でもよい。省くと作品の lore/"), opt("--title", default="", help="原作の名前。資料に書いてあれば要らない"),
         opt("--at", action="append", default=[], metavar="時点", help="どこまで進んだ所か。「第12話」。原作が複数なら「原作=第12話」"),
         opt("--ver", action="append", default=[], metavar="版", help="漫画版、アニメ版など。原作が複数なら「原作=版」"),
         opt("--who", action="append", default=[], help="場面に出る人物。人数だけ書く"), opt("--pov", help="視点人物。知らないことを伏せる"),
         opt("--scene", default="", help="どんな場面か"), opt("--count", type=int, default=8, help="出来事をいくつ出すか"), opt("--out", help="書き出し先"))
def lore_(a):
    from .lore import audit as audits, book as books, gather as sources, match as matches, pack as packs
    try:
        work = work_of(a)
    except ZenithError:
        require(not a.work, f"{a.work}：作品フォルダではない")
        work = None
    clocks = dict(work.config.get("clocks", {})) if work else {}
    names = {who: work.names(who) for who in work.people} if work else {}
    if a.do == "gather":
        require(a.paths, "読み込む資料のファイルを書く")
        require(a.out or work, "--out に、書き出し先を書く")
        rows, left, report = sources.gather(a.paths, a.title)
        out = Path(a.out) if a.out else work.root / "lore" / f"{a.title or Path(a.paths[0]).stem}.jsonl"
        require(not out.exists(), f"{out} がもうある。--out で別の名前にするか、消してから読み直す")
        if rows:
            write_text(out, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        rest = out.with_name(out.stem + ".未変換.tsv")
        if left:
            write_text(rest, sources.ask(left))
        made = books.Lore(rows, clocks, names)
        loose = [w for w, when, _ in made.works() if not when]
        count = Counter(packs.KIND[r["kind"]] for r in rows)
        return dict(書き出し=str(out) if rows else None, 行=len(rows), 内訳=dict(count), 資料=report, 食い違い=audits.audit(made)["食い違い"][:20] or "なし",
                    **({"未変換": f"{len(left)}件。{rest} を見て、表を直して読み直す"} if left else {}),
                    **({"次": f"zenith.json の clocks に、どこまで進んだ所かを書く：{'、'.join(f'「{w}」' for w in loose)}"} if work and loose else {}))
    if a.file:
        rows, left = books.load(a.file, a.title)
        require(rows, "資料から、使える行が1つも読めない。`zenith lore gather` で、読めなかった理由を見る")
    else:
        require(work and books.of(work), "原作資料が無い。`--file 資料` を渡すか、作品フォルダで `zenith lore gather` を動かす")
        rows, left = books.read(sorted((work.root / "lore").glob("*.jsonl"))), []
    titles = list(dict.fromkeys(r["work"] for r in rows))
    for given, key in ((a.at, "at"), (a.ver, "ver")):
        for x in given:
            title, _, value = x.rpartition("=")
            require(not title or title in titles, f"資料に無い原作：{title}（あるのは {'、'.join(titles)}）")
            for t in [title] if title else titles:
                old = clocks.get(t, {})
                clocks[t] = {**(old if isinstance(old, dict) else dict(at=old)), key: value}
    lore = books.Lore(rows, clocks, names)
    if a.do == "pack":
        made = packs.bundle(lore, a.who, a.pov, a.scene, a.count)
        if a.out:
            write_text(a.out, made)
        return dict(書き出し=a.out, 字数=len(made)) if a.out else made
    if a.do == "audit":
        return dict(audits.audit(lore), **({"読めなかった行": [f"{x['file']} {x['where']}：{x['why']}" for x in left]} if left else {}))
    if a.do == "find":
        require(a.paths, "探す言葉を書く")
        return dict(found=packs.find(lore, " ".join(a.paths), a.count))
    require(a.paths, "突き合わせる稿のファイルを書く")
    out = [dict(file=Path(path).name, **f) for path in a.paths for f in matches.report(lore, read_text(path), a.who, a.pov)]
    return dict(時点=[f"{w}：{ver} {when or '指定なし'}".replace("： ", "：") for w, when, ver in lore.works()], 登場=a.who or "本文から拾った", warnings=out or "なし",
                **({} if a.pov else {"注意": "--pov が無いので、地の文が視点人物の知らないことを書いていても分からない"}))


@command("plot", "筋を作る。案を6つ出させ、読まれる案とつぶれる案を落としてから書かせる。同じフォルダを渡すと、続きから進む",
         opt("target", help="依頼を書いたファイルか、続きのフォルダ"), opt("--out", help="始める時の置き場所。作品の中で省くと plan/plots/依頼の名前"),
         opt("--pick", metavar="案", help="作者が案を選ぶ"), opt("--max-calls", type=int, help="モデルを呼んで進める。回数の上限。付けなければ、票を置くだけ"),
         opt("--via", choices=["claude", "local", "command"], default="claude"), opt("--model"), opt("--effort"), opt("--url"), opt("--command"))
def plot(a):
    from .plot.forge import Forge, start
    target, work = Path(a.target), near(a)
    if target.is_dir():
        inside = work and target.resolve().is_relative_to((work.root / "plan" / "plots").resolve())
        made = Forge(target, work if inside else None)
    else:
        require(a.out or work, "--out に、置き場所を書く")
        made = start(a.out or work.root / "plan" / "plots" / target.stem, read_text(target), None if a.out else work)
    if a.pick:
        require(made.doc, "まだ案が無い")
        return dict(made.pick(a.pick), **{"続き": f"zenith plot {made.root}"})
    if not a.max_calls:
        return made.move()
    options = {k: v for k, v in (("model", a.model), ("effort", a.effort), ("url", a.url), ("line", a.command)) if v}
    return made.run(a.max_calls, a.via, log=lambda m: print(m, file=sys.stderr), **options)


@command("rp", "なりきり：new 始める、turn 相手の番から票を作る、keep 返事を確かめて記録する、undo 巻き戻す、state いまの状態、go 止めた物語を続ける、play 手元のモデルと遊ぶ、propose 決まったことを正本の提案にする、card カードの読み書き",
         opt("do", choices=["new", "turn", "keep", "undo", "state", "stop", "go", "play", "propose", "card"]), opt("name", help="RP の名前。card では、読むファイルか、書き出す先（.json・.png・.charx）"),
         opt("file", nargs="?", help="turn は相手の番、keep は返事を書いたファイル"), opt("--say", help="turn：相手の番を、ここに直接書く"), opt("--count", type=int, default=1, help="undo：戻す回数"),
         opt("--me", help="new：利用者の人物"), opt("--play", action="append", default=[], metavar="人物", help="new：AI が演じる人物。何度でも書ける"), opt("--scene", help="new：始まりの場面"),
         opt("--time", metavar="21:30", help="new：始まりの時刻"), opt("--word", help="new：物語を止める合言葉"), opt("--ok", action="append", default=[], help="new：扱ってよいこと"), opt("--never", action="append", default=[], help="new：絶対に出さないこと"),
         opt("--card", help="new：キャラクターカードから始める"), opt("--out", help="new --card：作品の外で始める時の、新しい作品フォルダ"), opt("--who", help="card：書き出す正本の人物"), opt("--image", help="card：PNG に使う絵"),
         opt("--force", metavar="理由", help="keep：誤りがあっても記録する。年齢の関門は外せない"),
         opt("--via", choices=["local", "command"], help="省くと、zenith.json の models か local"), opt("--model"), opt("--url"), opt("--command"))
def rp(a):
    from .rp import cards, session, turn
    from .rp.play import route
    if a.do == "card":
        if not a.who:
            data = cards.read(a.name)
            _, start, tell = cards.adopt(data, "char")
            return dict(名前=data["name"], 作者=data["creator"], 説明=len(data["description"]), 世界設定=len(data.get("character_book", {}).get("entries", [])), 最初の一言=start["first"], 注意=tell)
        data, left = cards.export(work_of(a), a.who)
        return dict(file=str(cards.write(data, a.name, a.image)), **({"入れていない秘密": left} if left else {}))
    if a.do == "new" and a.card:
        return _from_card(a, cards, session)
    work = work_of(a)
    if a.do == "new":
        require(a.me and a.play, "--me に利用者の人物、--play に AI が演じる人物を書く")
        made = session.create(work, a.name, _deal(a, dict(me=a.me, cast=a.play)))
        return dict(folder=str(made.root), next=f"zenith rp turn {a.name} --say 「…」")
    made = session.Session(work, a.name)
    if a.do == "turn":
        require(a.say or a.file, "相手の番を、--say かファイルで渡す")
        return turn.ask(made, a.say or read_text(a.file))
    if a.do == "keep":
        require(a.file, "返事を書いたファイルを渡す")
        return turn.keep(made, read_text(a.file), force=a.force)
    if a.do == "undo":
        made.undo(a.count)
    elif a.do in ("stop", "go"):
        made.add(a.do)
    elif a.do == "propose":
        return turn.propose(made)
    elif a.do == "play":
        from .rp.play import play
        given = {k: v for k, v in (("via", a.via), ("model", a.model), ("url", a.url), ("command", a.command)) if v}
        setting = {**route(work), **given}
        return play(made, setting.pop("via", "local"), **{{"command": "line"}.get(k, k): v for k, v in setting.items()})
    return turn.show(made)


def _deal(a, doc):
    if a.time:
        m = re.fullmatch(r"(\d{1,2}):(\d{2})", a.time)
        require(m and int(m[1]) < 24 and int(m[2]) < 60, "--time は 21:30 の形")
        doc = dict(doc, clock=int(m[1]) * 60 + int(m[2]))
    limits = {k: v for k, v in (("do", a.ok), ("never", a.never), ("word", a.word)) if v}
    return {**doc, **({"scene": a.scene} if a.scene else {}), **({"limits": limits} if limits else {})}


def _from_card(a, cards, session):
    """カードから始める。作品の外なら、作品フォルダも作る。"""
    from .base import save
    from .store import Work, create
    data = cards.read(a.card)
    me = a.me or "相手"
    canon, start, tell = cards.adopt(data, "char", me)
    work = None if a.out else near(a)
    if work:
        path = work.root / "plan" / "proposals" / f"card-{a.name}.json"
        save(path, canon)
        return dict(file=str(path), 最初の一言=start["first"], 注意=tell, next=f"人物の ID を付け直して `zenith adopt {path}`。そのあと `zenith rp new {a.name} --me … --play …`")
    require(a.out, "--out に、新しい作品フォルダを書く")
    root = create(a.out, data["name"])
    save(root / "canon/people.json", {"people": {**canon["people"], "me": {"name": me}}})
    doc = _deal(a, dict(me="me", cast=["char"]))
    doc.setdefault("scene", start["scene"] or start["first"] or data["name"])
    if "character_book" in data:
        doc["book"] = "book.json"
    made = session.create(Work(root), a.name, doc)
    if "book" in doc:
        save(made.root / "book.json", data["character_book"])
    if start["first"]:
        made.add("turn", user="（始まり）", reply=start["first"], delta={"minutes": 0}, why="カードの最初の一言")
    return dict(folder=str(made.root), 最初の一言=start["first"], 注意=tell, next=f"cd {root} && zenith rp turn {a.name} --say 「…」（手元のモデルなら `zenith rp play {a.name}`）")


@command("duel", "書き手を伏せた2〜4稿の比較：lay 判定役の票、collect その集計、ballot 人に渡す投票用紙、count 票の集計",
         opt("do", choices=["lay", "collect", "ballot", "count"]), opt("files", nargs="*", help="lay は2〜4稿。ballot は1組2〜4稿で、組の間に / を置く。count は集めた答え"),
         opt("--scene", help="lay：依頼の元になる場面カード"), opt("--ask", help="lay：カードの代わりに、依頼を書いたファイル"),
         opt("--out", help="置き場所。省くと、作品の desk/ か reports/ballot/"), opt("--title", default="読みくらべ", help="ballot：用紙の見出し"))
def duel(a):
    from .judge import ballot
    from .judge import duel as judge
    work = work_of(a) if a.scene or not a.out else None
    folder = Path(a.out) if a.out else work.root / ("desk" if a.do in ("lay", "collect") else "reports/ballot")
    if a.do == "lay":
        require(2 <= len(a.files) <= 4, "比べる稿を、2〜4つ渡す")
        require(a.scene or a.ask, "--scene か --ask が要る。依頼が無いと、約束を守ったかを見られない")
        ask = judge.brief(work, work.card(a.scene)) if a.scene else read_text(a.ask)
        return dict(tickets=judge.lay(folder, ask, *map(read_text, a.files)), next="2枚を、別々の判定役に渡す。返事がそろったら `zenith duel collect`")
    if a.do == "collect":
        return judge.collect(folder)
    if a.do == "ballot":
        sets = [[]]
        for f in a.files:
            sets.append([]) if f == "/" else sets[-1].append(f)
        return ballot.make(folder, sets, a.title)
    return ballot.count(folder, a.files)


@command("trpg", "卓上ゲーム：new 設定のひな形、check 詰まる所・漏れる所・判定の書式、out 進行役の資料・配る紙・ココフォリアの駒",
         opt("do", choices=["new", "check", "out"]), opt("--out", help="省くと out/trpg"))
def trpg(a):
    from .base import save
    from .trpg.check import inspect
    from .trpg.out import emit
    from .trpg.table import NAME, SAMPLE, Table
    work = work_of(a)
    if a.do == "new":
        require(not (work.root / NAME).exists(), f"{NAME} は、もうある")
        save(work.root / NAME, SAMPLE)
        return dict(file=str(work.root / NAME), next="中身を書き替えて `zenith trpg check`。書き方は guide/trpg.md")
    table = Table(work)
    if a.do == "out":
        return emit(table, Path(a.out) if a.out else work.root / "out" / "trpg")
    result = inspect(table)
    return dict(errors=[f for f in result["findings"] if f["severity"] == "error"], warnings=[f for f in result["findings"] if f["severity"] == "warn"], unseen=result["unseen"])


@command("publish", "確定稿を1冊にする：epub 縦書きの EPUB 3、text 組版や校正へ渡す通し原稿",
         opt("form", choices=["epub", "text"]), opt("--out", help="省くと out/題.epub"), opt("--cover", help="表紙の画像"), opt("--yoko", action="store_true", help="横書きにする"), opt("--branch"))
def publish(a):
    from . import publish as shelf
    from .store import rights
    work = work_of(a)
    cover = Path(a.cover) if a.cover else None
    require(cover is None or cover.is_file(), f"{cover}：表紙が無い")
    chapters, waiting = shelf.build(work, a.branch)
    gaps = rights.missing(work, [cover] if cover else [])
    if gaps and work.config.get("commercial"):
        return dict(errors=gaps, note="商用の作品。許諾の記録がそろうまで書き出さない")
    name = re.sub(r'[\\/:*?"<>|\s]+', "_", work.config["title"])
    out = Path(a.out) if a.out else work.root / "out" / f"{name}.{'epub' if a.form == 'epub' else 'txt'}"
    if a.form == "epub":
        shelf.epub(work, chapters, out, cover, not a.yoko)
    else:
        write_text(out, shelf.plain(work, chapters))
    done = dict(file=str(out), 章=len(chapters), 字数=sum(len(body.strip()) for c in chapters for _, body in c.scenes))
    if waiting:
        done["まだ確定していないので入れていない場面"] = waiting
    if gaps:
        done["許諾の記録が無い素材"] = [g["name"] for g in gaps]
    if not work.config.get("author"):
        done["注意"] = "zenith.json に author が無いので、著者名が入っていない"
    return done


@command("rights", "誰が何を書いたかと、素材の許諾の記録。add で素材を1件足す", opt("do", nargs="?", choices=["show", "add"], default="show"),
         opt("--name"), opt("--kind", choices=["material", "design", "translation"], default="material"), opt("--license"), opt("--holder"), opt("--proof", help="契約書や利用規約の場所"),
         opt("--by", choices=["ai", "human", "both"]), opt("--tool"), opt("--note"))
def rights_(a):
    from .store import rights
    work = work_of(a)
    if a.do == "add":
        require(a.name, "--name に、素材の名前か、正本の出典ID・画像のファイル名を書く")
        row = {k: getattr(a, k) for k in ("kind", "name", "license", "holder", "proof", "by", "tool", "note") if getattr(a, k)}
        return dict(added=rights.add(work, row), 足りない許諾=rights.missing(work))
    return dict(rights.summary(work), 足りない許諾=rights.missing(work))


@command("migrate", "1.x の scene・threads・chronicle・turns を作品フォルダへ移す", opt("files", nargs="+"), opt("--out", required=True))
def migrate(a):
    from .store.migrate import convert
    return convert(a.files, a.out)


def options():
    parser = argparse.ArgumentParser(prog="zenith", description=__doc__)
    parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
    parser.add_argument("--work", help="作品フォルダ")
    parser.add_argument("--json", action="store_true", help="JSON で返す")
    sub = parser.add_subparsers(dest="op", required=True, metavar="コマンド")
    for name, (help_, opts, _) in COMMANDS.items():
        p = sub.add_parser(name, help=help_, description=help_)
        for names, kw in opts:
            p.add_argument(*names, **kw)
        # どちらの位置に書いても効くようにする。
        p.add_argument("--work", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
        p.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    return parser


def failed(result):
    return isinstance(result, dict) and (bool(result.get("errors")) or result.get("accepted") is False)


def main(argv=None):
    a = options().parse_args(argv)
    try:
        result = COMMANDS[a.op][2](a)
    except ZenithError as error:
        print(f"zenith: {error}", file=sys.stderr)
        return 2
    except OSError as error:
        print(f"zenith: {type(error).__name__}：{error.filename or error}", file=sys.stderr)
        return 2
    if result is None:
        return 0
    if isinstance(result, str):
        sys.stdout.write(result if result.endswith("\n") else result + "\n")
        return 0
    print(json.dumps(result, ensure_ascii=False, indent=1) if a.json else pretty(result))
    return int(failed(result))


__all__ = ["COMMANDS", "main", "options", "parse_json", "read_text", "Path"]
