"""Client tests against a stub server. All characters and lines are fictional, invented for this repository."""
import io
import json
from contextlib import redirect_stdout, redirect_stderr
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import threading
import unittest
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "client"))
import zenith_engine as ze  # noqa: E402

VOICE = {
    "characterId": "minato",
    "names": ["ミナト"],
    "works": ["霧凪島の灯台", "霧凪島の郵便船"],
    "profile": {"lines": 7, "averageChars": 24.5, "exclamationRate": 0.0, "questionRate": 0.0,
                "ellipsisRate": 0.28, "endings": [{"ending": "ないな", "count": 1}],
                "pronouns": [{"pronoun": "俺", "lines": 3}]},
    "samples": [{"character": "ミナト", "work": "霧凪島の灯台", "scene": "第1場 灯台の朝",
                 "source": "demo.jsonl", "text": "俺はこの灯台で生まれたんだ"}],
    "basis": "profile は全 7 件の台詞から機械的に数えた値。",
}


class Stub(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body, code=200):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/health":
            self.reply({"status": "ok", "characters": 3, "lines": 16, "skippedLines": 0,
                        "corpusDir": "./corpus", "rustxngBaseUrl": "http://127.0.0.1:29483",
                        "rustxngEnabled": True})
        elif path == "/api/characters":
            self.reply([{"characterId": "minato", "names": ["ミナト"],
                         "works": ["霧凪島の灯台", "霧凪島の郵便船"], "lines": 7}])
        elif path == "/api/search":
            q = parse_qs(urlparse(self.path).query).get("q", [""])[0]
            self.reply({"query": q, "hits": [{"characterId": "minato", "character": "ミナト",
                                               "work": "霧凪島の灯台", "scene": "第3場 嵐の夜",
                                               "source": "demo.jsonl", "text": "光が届いているか", "score": 3}],
                        "web": [], "note": ""})
        elif path == "/api/characters/minato/voice":
            self.reply(VOICE)
        else:
            self.reply({"error": "not found"}, 404)


class ClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def test_status(self):
        body = ze.status(self.base)
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["lines"], 16)

    def test_characters_groups_works(self):
        rows = ze.characters(self.base)
        self.assertEqual(rows[0]["characterId"], "minato")
        self.assertEqual(len(rows[0]["works"]), 2)

    def test_search_hits_carry_speaker_and_scene(self):
        body = ze.search(self.base, "灯台")
        hit = body["hits"][0]
        self.assertEqual((hit["character"], hit["scene"]), ("ミナト", "第3場 嵐の夜"))

    def test_voice_adds_citations_and_rule(self):
        body = ze.voice(self.base, "minato")
        self.assertEqual(body["citations"][0]["source"], "demo.jsonl")
        self.assertIn("推測", body["rule"])
        self.assertEqual(body["profile"]["pronouns"][0]["pronoun"], "俺")

    def test_unknown_character_is_an_error(self):
        with self.assertRaises(ValueError):
            ze.voice(self.base, "nobody")

    def test_unreachable_service_explains_itself(self):
        with self.assertRaises(ValueError) as ctx:
            ze.status("http://127.0.0.1:1")
        self.assertIn("任意のローカル連携", str(ctx.exception))

    def test_cli(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = ze.main(["--base-url", self.base, "search", "灯台"])
        self.assertEqual(code, 0, err.getvalue())
        self.assertEqual(json.loads(out.getvalue())["hits"][0]["characterId"], "minato")
        with redirect_stdout(out), redirect_stderr(err):
            code = ze.main(["--base-url", "http://127.0.0.1:1", "status"])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
