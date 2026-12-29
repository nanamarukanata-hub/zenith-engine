"""手元のサーバー。台詞の検索、声、辻褄を HTTP と JSON で返す。読むだけで、作品も台詞集も書き換えない。

`/api/health`・`/api/characters`・`/api/characters/{id}/voice`・`/api/search` は、0.1.0 と同じ形で返す。
自分の端末からだけ使える：127.0.0.1 で待ち、宛先の名が違う要求と、よそのサイトのページから来た要求は断る。
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
from threading import Lock
from urllib.parse import parse_qs, unquote, urlsplit

from .. import __version__
from ..base import ZenithError, require
from ..recall.lines import Lines, corpora
from ..store import Work
from ..voice import book as books, match as voices, pack as packs
from . import web

PORT, CORPUS, BODY = 18081, "./corpus", 4 * 1024 * 1024
BASIS = "profile は全 {} 件の台詞から機械的に数えた値。再現の根拠は samples の取得台詞に置くこと。サンプルに無い場面・相手・感情の台詞は推測として扱う。"


class Stop(Exception):
    def __init__(self, code, why):
        super().__init__(why)
        self.code = code


class Shelf:
    """読む物の置き場。作品フォルダか、台詞集のフォルダ。中のファイルが変われば、読み直す。"""

    def __init__(self, corpus=CORPUS, work=None):
        self.place = work.root if work else Path(corpus)
        self.given, self.of_work = str(work.root / "lines" if work else corpus), bool(work)
        self.stamp, self.lock = None, Lock()

    def files(self):
        if not self.of_work:
            return sorted(self.place.glob("*.jsonl")) if self.place.is_dir() else []
        return [self.place / "zenith.json", *(p for d in ("canon", "lines", "lore") for p in sorted((self.place / d).rglob("*.json*"))), *sorted(self.place.glob("*.json*"))]

    def look(self):
        """いまの中身。(台詞, 声, 作品, 人物の呼び名)"""
        with self.lock:
            files = self.files()
            stamp = [(str(p), s.st_mtime_ns, s.st_size) for p in files for s in [p.stat()]]
            if stamp != self.stamp:
                work = Work(self.place) if self.of_work else None
                lines = corpora(work, need=False) if work else Lines.read(*files, lenient=True)
                book = books.of(work) if work else books.make(lines) if lines.rows else None
                self.held, self.stamp = (lines, book, work, {w: work.names(w) for w in work.people} if work else {}), stamp
            return self.held


def health(shelf, _):
    lines, _, _, _ = shelf.look()
    return dict(status="ok", characters=len(lines.people()), lines=len(lines.rows), skippedLines=lines.skipped, corpusDir=shelf.given,
                rustxngBaseUrl=web.base(), rustxngEnabled=web.enabled(), version=__version__)


def characters(shelf, _):
    return [dict(characterId=p["id"], names=p["names"], works=p["works"], lines=p["lines"]) for p in shelf.look()[0].people()]


def search(shelf, q):
    query, limit = q.need("q"), q.number("limit", 20)
    found = shelf.look()[0].search(query, q.one("character"), q.one("work"), q.one("scene"), limit) if query else []
    hits = [{k: r[k] for k in ("characterId", "character", "work", "scene", "source", "text", "score")} for r in found]
    rows, note = web.search(query, limit) if query and q.one("web").lower() == "true" else ([], "索引内の検索のみ。外部検索は web=true で別枠に付く。")
    return dict(query=query, hits=hits, web=rows, note=note)


def voice(shelf, q, who):
    lines, limit = shelf.look()[0], min(200, max(1, q.number("limit", 20)))
    mine = [r for r in lines.rows if r["characterId"] == who]
    if not mine:
        raise Stop(404, f"unknown characterId: {who}")
    v = Lines(mine).voice(who, samples=1)
    work, scene = q.one("work"), q.one("scene")
    shown = [r for r in mine if (not work or r["work"] == work) and (not scene or scene in r["scene"]) and id(r) not in lines.unsure]
    profile = dict(lines=v["lines"], averageChars=v["average"], exclamationRate=v["exclaim"], questionRate=v["question"], ellipsisRate=v["pause"],
                   endings=[dict(ending=e, count=n) for e, n in v["endings"]], pronouns=[dict(pronoun=w, lines=n) for w, n in v["first"].items()])
    return dict(characterId=who, names=list(dict.fromkeys(r["character"] for r in mine)), works=v["works"], profile=profile,
                samples=[{k: r[k] for k in ("character", "work", "scene", "source", "text")} for r in shown[:limit]], basis=BASIS.format(len(mine)))


def spoken(shelf):
    _, book, work, names = shelf.look()
    if not book:
        raise Stop(404, "台詞集が無い")
    return book, names


def voice_pack(shelf, q):
    book, names = spoken(shelf)
    return dict(text=packs.bundle(book, [book.find(w) for w in q.all("who")], q.one("scene"), q.one("mood"), min(30, max(1, q.number("count", 8)))))


def voice_match(shelf, q):
    book, names = spoken(shelf)
    return voices.said(book, [("送られた文章", q.need("text"))], names)


def told(shelf):
    from ..lore import book as lores
    work = shelf.look()[2]
    if not (work and lores.of(work)):
        raise Stop(404, "原作資料が無い。作品フォルダの中で起動し、その作品で `zenith lore gather` を済ませておく")
    return lores.of(work)


def lore_pack(shelf, q):
    from ..lore import pack
    require(q.all("who"), "who に、場面に出る人物を書く")
    return dict(text=pack.bundle(told(shelf), q.all("who"), q.one("pov") or None, q.one("scene"), min(30, max(1, q.number("count", 8)))))


def lore_search(shelf, q):
    from ..lore import pack
    return dict(found=pack.find(told(shelf), q.need("q"), min(100, max(1, q.number("limit", 10)))))


def lore_check(shelf, q):
    from ..lore import match
    return dict(warnings=match.report(told(shelf), q.need("text"), q.all("who"), q.one("pov") or None))


ROUTES = [("GET", "/api/health", health), ("GET", "/api/characters", characters), ("GET", "/api/characters/{id}/voice", voice), ("GET", "/api/search", search),
          ("GET", "/api/voice/pack", voice_pack), ("POST", "/api/voice/match", voice_match),
          ("GET", "/api/lore/pack", lore_pack), ("GET", "/api/lore/search", lore_search), ("POST", "/api/lore/check", lore_check)]


class Query:
    """名前 → 値の並び。URL の後ろか、送られた JSON から作る。"""

    def __init__(self, values):
        self.values = values

    def all(self, name):
        return [v for v in self.values.get(name, []) if v.strip()]

    def one(self, name):
        return (self.values.get(name) or [""])[0]

    def need(self, name):
        require(name in self.values, f"{name} が要る")
        return self.one(name)

    def number(self, name, default):
        value = self.one(name) or str(default)
        require(re.fullmatch(r"-?\d{1,9}", value), f"{name} は整数で書く")
        return int(value)


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version, timeout = f"zenith-engine/{__version__}", "", 30

    def log_message(self, *_):
        pass

    def reply(self, code, body, **more):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        for name, value in {"Content-Type": "application/json; charset=utf-8", "Content-Length": str(len(data)), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", **more}.items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def guard(self):
        """悪意のあるページが、名前の付け替えや別のサイトからの要求で、手元の台詞集を読めないようにする。"""
        port = self.server.server_address[1]
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}", *(("127.0.0.1", "localhost") if port == 80 else ())}
        asked = self.headers.get_all("Host") or []
        if len(asked) != 1 or asked[0].strip().lower() not in hosts:
            raise Stop(403, "Host が違う。この端末から 127.0.0.1 か localhost で開く")
        origin = self.headers.get("Origin")
        if origin and origin.lower() not in {"http://" + h for h in hosts} or self.headers.get("Sec-Fetch-Site", "none") not in ("none", "same-origin"):
            raise Stop(403, "よそのサイトからの要求には答えない")

    def sent(self):
        if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
            raise Stop(415, "Content-Type は application/json")
        size = self.headers.get("Content-Length") or ""
        if not re.fullmatch(r"\d{1,12}", size):
            raise Stop(411, "Content-Length が要る")
        if int(size) > BODY:
            raise Stop(413, f"{BODY // 1048576}MB を超えている")
        try:
            body = json.loads(self.rfile.read(int(size)).decode("utf-8"))
        except ValueError:
            raise Stop(400, "JSON として読めない") from None
        good = isinstance(body, dict) and all(isinstance(v, str) or isinstance(v, list) and all(isinstance(x, str) for x in v) for v in body.values())
        require(good, "文字列か、文字列の配列を持つオブジェクトを送る")
        return {k: v if isinstance(v, list) else [v] for k, v in body.items()}

    def answer(self):
        url = urlsplit(self.path)
        method, allowed = "GET" if self.command == "HEAD" else self.command, []
        if url.path == "/":
            return dict(name="zenith-engine", version=__version__, routes=[f"{m} {p}" for m, p, _ in ROUTES])
        for verb, path, run in ROUTES:
            hit = re.fullmatch(path.replace("{id}", "([^/]+)"), url.path)
            if hit and verb == method:
                return run(self.server.shelf, Query(self.sent() if verb == "POST" else parse_qs(url.query, keep_blank_values=True)), *map(unquote, hit.groups()))
            if hit:
                allowed.append(verb)
        raise Stop(405, f"{'・'.join(allowed)} で呼ぶ") if allowed else Stop(404, "その場所は無い")

    def work(self):
        try:
            self.guard()
            code, body = 200, self.answer()
        except Stop as error:
            code, body = error.code, dict(error=str(error))
        except ZenithError as error:
            code, body = 400, dict(error=str(error))
        except TimeoutError:
            raise
        except Exception as error:  # noqa: BLE001 1つの要求の失敗で、サーバーを止めない
            code, body = 500, dict(error=f"{type(error).__name__}")
        self.reply(code, body)

    do_GET = do_POST = do_HEAD = work


def make(port=None, corpus=None, work=None):
    raw = str(port if port is not None else os.environ.get("ZENITH_ENGINE_PORT") or PORT)
    require(re.fullmatch(r"\d{1,5}", raw) and int(raw) < 65536, f"ポートは 0〜65535（{raw}）")
    server = ThreadingHTTPServer(("127.0.0.1", int(raw)), Handler)
    server.daemon_threads = True
    server.shelf = Shelf(corpus or os.environ.get("ZENITH_ENGINE_CORPUS") or CORPUS, work)
    return server


def run(port=None, corpus=None, work=None):
    server = make(port, corpus, work)
    try:
        lines = server.shelf.look()[0]
        print(f"http://127.0.0.1:{server.server_address[1]}　{server.shelf.given}：{len(lines.people())}人・{len(lines.rows)}行" + (f"（読めない{lines.skipped}行は飛ばした）" if lines.skipped else "") + "。Ctrl+C で止める", flush=True)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
