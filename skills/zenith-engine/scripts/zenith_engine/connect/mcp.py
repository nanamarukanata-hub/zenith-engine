"""MCP サーバー（標準入出力）。コマンドを動かせない導入先のための、もう1つの入口。

2026-07-28 の版（server/discover）と、それより前の版（initialize）の両方に答える。
確定・採用・取り消しは公開しない。作者が、自分の手で行う。
"""
import json
from pathlib import Path
import re
import sys

from .. import __version__
from ..base import ZenithError, read_text, require
from ..store import Work, find

MODERN = "2026-07-28"
LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
META = "io.modelcontextprotocol/"
TEXT = {"type": "string"}
# プラグインとして入ると、サーバーはプラグインの保存先で起動する。作品の場所は、道具ごとに受け取る。
WORK = dict(TEXT, description="作品フォルダ（zenith.json のある所）の絶対パス。省くと、サーバーを起動した場所から探す")


def tool(name, title, about, run, read_only=True, more=None, **fields):
    """more は、省いてよい引数。"""
    need, fields = list(fields), dict(fields, **(more or {}), work=WORK)
    return name, dict(run=run, spec=dict(name=name, title=title, description=about, inputSchema=dict(type="object", properties=fields, required=need, additionalProperties=False),
                                         annotations=dict(readOnlyHint=read_only, destructiveHint=False, openWorldHint=False)))


def status(work, _):
    from ..direct.flow import overview
    return overview(work)


def next_(work, _):
    from ..direct import flow
    move = flow.step(work)
    return dict(move, ticket=flow.ticket(work, move))


def answer(work, a):
    from ..direct import desk, flow
    move = flow.step(work)
    require(move["role"] == a["role"] and move.get("scene", move.get("task")) == a["scene"], f"今の番は {move['role']}（{move.get('scene', move.get('task', '—'))}）。zenith_next を呼び直す")
    return dict(saved=desk.store(work, move, a["text"]), next=flow.step(Work(work.root)))


def check(work, a):
    from ..check import inspect
    from ..store.commit import drafts
    past = drafts(work, a["scene"])
    require(past, f"{a['scene']} の稿が無い")
    found = inspect(work, work.card(a["scene"]), read_text(past[-1]))["findings"]
    return dict(draft=past[-1].name, findings=[{k: f[k] for k in ("line", "severity", "title", "quote", "detail", "fix")} for f in found if f["severity"] != "note"])


def recall(work, a):
    from ..recall.index import of_work
    return [dict(id=k, text=work.facts[k]["text"], secret="secret" in work.facts[k]) for k, _ in of_work(work).search(a["query"], 8)]


def gap(work, _):
    from ..check.gap import chart, table
    return table(work, chart(work))


def alibi(work, _):
    from ..check.alibi import report, table
    return table(report(work))


def several(value):
    return [w for w in re.split(r"[、,\n]", value or "") if w.strip()]


def voices(work):
    from ..voice import book
    found = book.of(work)
    require(found, "台詞集が無い。作者が `zenith voice gather 資料` か、確定稿から作る")
    return found


def sources(work):
    from ..lore import book
    found = book.of(work)
    require(found, "原作資料が無い。作者が `zenith lore gather 表` で読み込む")
    return found


def voice(work, a):
    from ..voice import pack
    book = voices(work)
    return pack.bundle(book, [book.find(w) for w in several(a["who"])], a.get("scene", ""), a.get("mood", ""))


def voice_check(work, a):
    from ..voice import match
    return match.said(voices(work), [("送られた文章", a["text"])], {w: work.names(w) for w in work.people})


def lore(work, a):
    from ..lore import pack
    return pack.bundle(sources(work), several(a["who"]), a.get("pov") or None, a.get("scene", ""))


def lore_check(work, a):
    from ..lore import match
    return dict(warnings=match.report(sources(work), a["text"], several(a.get("who")), a.get("pov") or None) or "なし")


def rp_turn(work, a):
    from ..rp.session import Session
    from ..rp.turn import ask
    got = ask(Session(work, a["rp"]), a["say"])
    return got if "止まった" in got else dict(ticket=read_text(got["ticket"]), next="この票だけで返事を書き、zenith_rp_keep に渡す。通った本文だけを、利用者に見せる")


def rp_keep(work, a):
    from ..rp.session import Session
    from ..rp.turn import keep
    got = keep(Session(work, a["rp"]), a["reply"])
    return got if got["kept"] else dict(got, errors=[{k: f[k] for k in ("line", "title", "quote", "detail", "fix")} for f in got["errors"]], hint="その所を直して、zenith_rp_keep にもう一度渡す")


WHO = dict(TEXT, description="場面に出る人物。名前かIDを「、」で区切る")
POV = dict(TEXT, description="視点人物。渡すと、その人物が知らないことを伏せる")
SCENE = dict(TEXT, description="どんな場面か。近い見本や出来事を選ぶのに使う")

TOOLS = dict([
    tool("zenith_status", "作品の現在地", "どこまで確定し、次に何をするか。作業の始めに呼ぶ。", status),
    tool("zenith_next", "次の作業票", "次の役と、その役がすべき仕事の全文。書く時は、この票だけを根拠にする。role が author なら、作者の判断を待つ。", next_),
    tool("zenith_answer", "返事を渡す", "作業票への返事を保存し、検査する。確定はしない。", answer, False,
         role={"type": "string", "enum": ["architect", "writer", "reviser", "verifier", "reader"]}, scene=dict(TEXT, description="場面のID。architect は people か card"), text=dict(TEXT, description="返事の全文")),
    tool("zenith_check", "稿の検査", "最新の稿の、誤りと読み直す所。", check, scene=dict(TEXT)),
    tool("zenith_recall", "設定を探す", "言い換えにも当たる設定の検索。秘密の事実も返すので、執筆中は使わない。", recall, query=dict(TEXT)),
    tool("zenith_gap", "情報差の地図", "場面ごとに、読者と人物が何を知り、何を知らないか。", gap),
    tool("zenith_alibi", "時間割と証言", "誰がいつどこにいたか。移動が間に合わない所、証言と事実のずれ、見破れない嘘、解けない思い込み。真相も出るので、執筆中は使わない。", alibi),
    tool("zenith_voice", "声の手本", "実際の台詞から数えた話し方と、場面に近い見本。既存の人物の台詞を書く前に読む。言い回しは写さない。", voice, more=dict(scene=SCENE, mood=dict(TEXT, description="様子。怒り、強がり、など")), who=WHO),
    tool("zenith_voice_check", "台詞の突き合わせ", "書いた台詞が、その人物に見えるか。一人称、呼び方、口調、丸写しを見る。", voice_check, text=dict(TEXT, description="話者の分かる文章。「名前「台詞」」の並びか、小説の本文")),
    tool("zenith_lore", "原作の束", "場面の時点で使える、呼び方・関係・能力・出来事・禁じ手。先の出来事は、件数だけ知らせる。", lore, more=dict(pov=POV, scene=SCENE), who=WHO),
    tool("zenith_rp_turn", "なりきり：返事の票", "利用者の番を渡すと、人物・いまの状態・約束・近い過去のやり取りをまとめた、返事1回分の票を返す。始める前に、作者が `zenith rp new` で用意する。", rp_turn, False, rp=dict(TEXT, description="RP の名前"), say=dict(TEXT, description="利用者の番の全文")),
    tool("zenith_rp_keep", "なりきり：返事を記録", "返事を検査し、通れば記録する。代筆、人格の崩れ、無かった思い出、知らないはずのことがあれば、記録せずに直す所を返す。", rp_keep, False, rp=dict(TEXT, description="RP の名前"), reply=dict(TEXT, description="返事の本文と、変わったことの JSON")),
    tool("zenith_lore_check", "原作との突き合わせ", "文章が、原作の時点・呼び方・知識・力と食い違わないか。", lore_check, more=dict(who=WHO, pov=POV), text=dict(TEXT, description="確かめる文章")),
])


class Server:
    def __init__(self, root):
        self.root = root

    def handle(self, message):
        """1つの要求に答える。通知には答えない。"""
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
            return dict(jsonrpc="2.0", id=None, error=dict(code=-32600, message="Invalid Request"))
        if "id" not in message:
            return None
        params = message.get("params") or {}
        version = (params.get("_meta") or {}).get(META + "protocolVersion")
        try:
            if version not in (None, MODERN, *LEGACY):
                raise Refusal(-32022, "Unsupported protocol version", dict(supported=[MODERN, *LEGACY], requested=version))
            result = self.answer(message["method"], params)
            if version == MODERN or message["method"] == "server/discover":
                result = dict(resultType="complete", **result)
                if message["method"] in ("server/discover", "tools/list"):
                    result.update(ttlMs=3600000, cacheScope="public")
            return dict(jsonrpc="2.0", id=message["id"], result=result)
        except Refusal as error:
            return dict(jsonrpc="2.0", id=message["id"], error=dict(code=error.code, message=str(error), **({"data": error.data} if error.data else {})))

    def answer(self, method, params):
        info = dict(name="zenith-engine", version=__version__)
        if method == "server/discover":
            return dict(supportedVersions=[MODERN, *LEGACY], capabilities=dict(tools={}), instructions=GUIDE, _meta={META + "serverInfo": info})
        if method == "initialize":
            asked = params.get("protocolVersion")
            return dict(protocolVersion=asked if asked in LEGACY else LEGACY[0], capabilities=dict(tools={}), serverInfo=info, instructions=GUIDE)
        if method == "ping":
            return {}
        if method == "tools/list":
            return dict(tools=[t["spec"] for t in TOOLS.values()])
        if method == "tools/call":
            return self.call(params.get("name"), params.get("arguments") or {})
        raise Refusal(-32601, "Method not found")

    def place(self, given):
        if given:
            require(Path(given).expanduser().is_absolute(), "work は絶対パスで渡す")
            return find(Path(given).expanduser())
        try:
            return find(self.root)
        except ZenithError as error:
            raise ZenithError(f"{error}。すでにあるなら、そのフォルダの絶対パスを work に渡す") from None

    def call(self, name, given):
        if name not in TOOLS:
            raise Refusal(-32602, f"Unknown tool: {name}")
        schema = TOOLS[name]["spec"]["inputSchema"]
        try:
            require(isinstance(given, dict) and set(schema["required"]) <= given.keys() <= schema["properties"].keys() and all(isinstance(v, str) for v in given.values()),
                    f"引数は {'・'.join(schema['properties']) or 'なし'}")
            value = TOOLS[name]["run"](Work(self.place(given.get("work"))), given)
        except ZenithError as error:
            return dict(content=[dict(type="text", text=str(error))], isError=True)
        return dict(content=[dict(type="text", text=value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=1))], isError=False)


class Refusal(Exception):
    def __init__(self, code, message, data=None):
        super().__init__(message)
        self.code, self.data = code, data


GUIDE = "長編とラノベの執筆エンジン。zenith_next で作業票を受け取り、票だけを読んで仕事をし、zenith_answer で返す。確定（accept）と正本の採用（adopt）は作者が行う。"


def serve(root, source=None, sink=None):
    source, sink, server = source or sys.stdin, sink or sys.stdout, Server(Path(root))
    for line in source:
        if not line.strip():
            continue
        try:
            reply = server.handle(json.loads(line))
        except json.JSONDecodeError:
            reply = dict(jsonrpc="2.0", id=None, error=dict(code=-32700, message="Parse error"))
        if reply is not None:
            sink.write(json.dumps(reply, ensure_ascii=False, separators=(",", ":")) + "\n")
            sink.flush()
