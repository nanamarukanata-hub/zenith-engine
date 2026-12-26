"""手元のサーバー。0.1.0 のクライアントを変えずに、本物のサーバーへつなぐ。"""
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
import http.client
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/zenith-engine/scripts"))
from zenith_engine.base import save  # noqa: E402
from zenith_engine.connect import serve, web  # noqa: E402
from zenith_engine.store import Work, create  # noqa: E402

# 0.1.0 のクライアントは本体と同じ名前なので、別の名で読む。
spec = importlib.util.spec_from_file_location("old_client", ROOT / "client/zenith_engine.py")
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)


def start(test, server):
    threading.Thread(target=server.serve_forever, args=(.02,), daemon=True).start()
    test.addCleanup(server.server_close)
    test.addCleanup(server.shutdown)
    return server.server_address[1]


class Search(BaseHTTPRequestHandler):
    """手元の検索の代わり。"""
    body, code, seen = {"results": []}, 200, []

    def log_message(self, *_):
        pass

    def do_GET(self):
        self.seen.append(self.path)
        data = json.dumps(self.body).encode() if not isinstance(self.body, bytes) else self.body
        self.send_response(self.code)
        if self.code == 302:
            self.send_header("Location", self.path + "&again=1")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Old(unittest.TestCase):
    def setUp(self):
        self.port = start(self, serve.make(0, ROOT / "corpus"))
        self.base = f"http://127.0.0.1:{self.port}"

    def test_every_old_call_works(self):
        body = old.status(self.base)
        self.assertEqual((body["status"], body["characters"], body["lines"], body["skippedLines"]), ("ok", 3, 16, 0))
        self.assertLessEqual({"corpusDir", "rustxngBaseUrl", "rustxngEnabled"}, body.keys())
        self.assertEqual(old.characters(self.base)[0], dict(characterId="minato", names=["ミナト"], works=["霧凪島の灯台", "霧凪島の郵便船"], lines=7))
        body = old.search(self.base, "灯台", "ミナト", "霧凪島の郵便船", "出航", 5)
        self.assertEqual(set(body), {"query", "hits", "web", "note"})
        self.assertEqual({(h["characterId"], h["work"]) for h in body["hits"]}, {("minato", "霧凪島の郵便船")})
        self.assertEqual(set(body["hits"][0]), {"characterId", "character", "work", "scene", "source", "text", "score"})
        self.assertEqual(old.search(self.base, "")["hits"], [])
        self.assertEqual(len(old.search(self.base, "灯台", limit=1)["hits"]), 1)

    def test_the_profile_counts_every_line_even_when_the_samples_are_narrowed(self):
        body = old.voice(self.base, "minato", "霧凪島の郵便船", limit=2)
        self.assertEqual(set(body), {"characterId", "names", "works", "profile", "samples", "basis", "citations", "rule"})
        self.assertEqual(set(body["profile"]), {"lines", "averageChars", "exclamationRate", "questionRate", "ellipsisRate", "endings", "pronouns"})
        self.assertEqual((body["profile"]["lines"], body["profile"]["pronouns"][0]["pronoun"]), (7, "俺"))
        self.assertEqual({s["work"] for s in body["samples"]}, {"霧凪島の郵便船"})
        with self.assertRaises(ValueError):
            old.voice(self.base, "nobody")

    def test_the_old_command_line(self):
        for args in (["status"], ["characters"], ["search", "灯台", "--web"], ["voice", "shiori"]):
            out = io.StringIO()
            with redirect_stdout(out), mock.patch.dict(os.environ, RUSTXNG_URL="http://127.0.0.1:1"):
                self.assertEqual(old.main(["--base-url", self.base, *args]), 0)
            json.loads(out.getvalue())


class Guard(unittest.TestCase):
    def setUp(self):
        self.port = start(self, serve.make(0, ROOT / "corpus"))

    def ask(self, method="GET", path="/api/health", body=None, **headers):
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(link.close)
        headers = {k.replace("_", "-"): v for k, v in headers.items()}
        link.request(method, path, body, headers)
        reply = link.getresponse()
        self.assertIsNone(reply.getheader("Access-Control-Allow-Origin"))
        return reply.status, json.loads(reply.read() or b"null")

    def test_only_this_machine_and_no_other_site(self):
        self.assertEqual(self.ask()[0], 200)
        self.assertEqual(self.ask(Host=f"localhost:{self.port}", Origin=f"http://localhost:{self.port}", Sec_Fetch_Site="same-origin")[0], 200)
        for bad in (dict(Host=f"evil.example:{self.port}"), dict(Host="127.0.0.1:1"), dict(Origin="https://evil.example"), dict(Origin="null"), dict(Sec_Fetch_Site="cross-site")):
            self.assertEqual(self.ask(**bad)[0], 403, bad)
        with serve.make(0) as server:
            self.assertEqual(server.server_address[0], "127.0.0.1")

    def test_what_it_refuses(self):
        good = {"Content_Type": "application/json"}
        for want, args, more in ((404, ("GET", "/api/nope"), {}), (404, ("GET", "/../zenith.json"), {}), (405, ("POST", "/api/search", "{}"), good), (405, ("GET", "/api/voice/match"), {}), (400, ("GET", "/api/search"), {}),
                                 (400, ("GET", "/api/search?q=a&limit=x"), {}), (415, ("POST", "/api/voice/match", "{}"), {"Content_Type": "text/plain"}), (400, ("POST", "/api/voice/match", "{"), good),
                                 (400, ("POST", "/api/voice/match", '{"text": 3}'), good), (400, ("POST", "/api/voice/match", "[]"), good), (413, ("POST", "/api/voice/match", "{}"), dict(good, Content_Length="99999999")),
                                 (404, ("GET", "/api/lore/search?q=a"), {})):
            code, body = self.ask(*args, **more)
            self.assertEqual((code, list(body)), (want, ["error"]), args)
        self.assertEqual(self.ask()[0], 200, "断った後も動いている")
        self.assertEqual(self.ask("HEAD"), (200, None))


class Shelf(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.root = Path(box.name) / "w"

    def lines(self, path, *rows):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(dict(dict(characterId="a", character="朝倉", work="本", scene="港", source="x"), **r), ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")

    def test_a_broken_line_is_counted_and_a_new_file_is_read(self):
        self.lines(self.root / "a.jsonl", dict(text="行くぞ"), dict(text=""))
        shelf = serve.Shelf(self.root)
        self.assertEqual((serve.health(shelf, None)["lines"], serve.health(shelf, None)["skippedLines"]), (1, 1))
        self.lines(self.root / "b.jsonl", dict(text="待て"))
        self.assertEqual(serve.health(shelf, None)["lines"], 2)
        self.assertEqual(serve.health(serve.Shelf(self.root / "無い所"), None)["lines"], 0)

    def test_a_work_keeps_its_clock_and_answers_about_lore(self):
        create(self.root, "続き", clocks={"本": "第3話"})
        save(self.root / "canon/a.json", {"people": {"a": {"name": "朝倉"}}})
        self.lines(self.root / "lines/x.jsonl", *[dict(text="俺が行く。", at="第2話")] * 30, dict(text="俺は船長になった。", at="第9話"), dict(text="俺はいつか話す。"))
        (self.root / "lore").mkdir()
        (self.root / "lore/x.jsonl").write_text(json.dumps(dict(id="n", kind="never", work="本", who="朝倉", text="海に入らない", source="x:1"), ensure_ascii=False) + "\n", encoding="utf-8")
        port = start(self, serve.make(0, work=Work(self.root)))
        base = f"http://127.0.0.1:{port}"
        self.assertEqual(old.search(base, "船長")["hits"], [], "先の話の台詞は出さない")
        body = old.voice(base, "a", limit=200)
        self.assertEqual((body["profile"]["lines"], len(body["samples"])), (31, 30), "前後を決められない台詞は、数えるだけ")
        get = lambda path, **q: old._get(base, path, q)  # noqa: E731
        self.assertIn("一人称：俺", get("/api/voice/pack", who="朝倉", scene="港")["text"])
        self.assertIn("海に入らない", get("/api/lore/pack", who="朝倉")["text"])
        self.assertEqual(get("/api/lore/search", q="海")["found"][0]["種類"], "禁じ手")

        def post(path, **body):
            link = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            self.addCleanup(link.close)
            link.request("POST", path, json.dumps(body, ensure_ascii=False).encode(), {"Content-Type": "application/json"})
            return json.loads(link.getresponse().read())
        self.assertIn("一人称", json.dumps(post("/api/voice/match", text="朝倉「私が行きます」\n朝倉「私は平気です」\n朝倉「私も」"), ensure_ascii=False))
        self.assertEqual([w["rule"] for w in post("/api/lore/check", text="　朝倉は海に入った。", who=["朝倉"], pov="朝倉")["warnings"]], ["lore_never"])


class Web(unittest.TestCase):
    def setUp(self):
        self.port = start(self, HTTPServer(("127.0.0.1", 0), Search))
        Search.body, Search.code, Search.seen = {"results": []}, 200, []
        at = mock.patch.dict(os.environ, RUSTXNG_URL=f"http://127.0.0.1:{self.port}/", RUSTXNG_ENABLED="true")
        at.start()
        self.addCleanup(at.stop)

    def test_results_stay_apart_from_the_lines(self):
        Search.body = {"results": [dict(title="灯台の話", url="https://example.com/a", content="文"), dict(title="変", url="javascript:alert(1)"), "x", dict(title=None, url="https://example.com/b")]}
        body = serve.search(serve.Shelf(ROOT / "corpus"), serve.Query({"q": ["灯台"], "web": ["true"]}))
        self.assertEqual(body["web"], [dict(title="灯台の話", url="https://example.com/a", content="文"), dict(title="", url="https://example.com/b", content="")])
        self.assertTrue(body["hits"])
        self.assertIn("根拠ではない", body["note"])
        self.assertIn("format=json", Search.seen[0])

    def test_a_broken_search_never_stops_the_lines(self):
        for body, code in ((b"<html>", 200), ({"results": 3}, 200), ([1], 200), ({}, 500), ({}, 302)):
            Search.body, Search.code = body, code
            self.assertEqual(web.search("灯台")[0], [], body)
        self.assertFalse([p for p in Search.seen if "again" in p], "送り先を変えられない")
        with mock.patch.dict(os.environ, RUSTXNG_URL="file:///etc"):
            self.assertIn("受け取れなかった", web.search("灯台")[1])
        with mock.patch.dict(os.environ, RUSTXNG_ENABLED="false"):
            seen = len(Search.seen)
            self.assertEqual(web.search("灯台")[0], [])
            self.assertEqual(len(Search.seen), seen)


if __name__ == "__main__":
    unittest.main()
