"""ZENITH Engine のキャラ索引サービスへ接続するクライアント。Python 標準機能だけ。

サービスは利用者が手元で起動する任意のローカル連携。接続できなくても、
このクライアント以外に影響はない。通信先は既定でローカルホストのみ。
"""
import argparse
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import urlopen

DEFAULT_URL = "http://127.0.0.1:18081"
TIMEOUT = 5


def base_url(explicit=None):
    return (explicit or os.environ.get("ZENITH_ENGINE_URL") or DEFAULT_URL).rstrip("/")


def _get(base, path, params=None):
    url = base + path
    if params:
        url += "?" + urlencode({k: v for k, v in params.items() if v is not None})
    try:
        with urlopen(url, timeout=TIMEOUT) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise ValueError(f"ZENITH Engine サービスがエラーを返しました（{exc.code}）: {base}{path}") from exc
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise ValueError(
            f"ZENITH Engine サービスに接続できません（{base}）。"
            "これは任意のローカル連携です。server/ を起動してから再実行してください。"
            f"詳細: {type(exc).__name__}") from exc


def status(base):
    return _get(base, "/api/health")


def characters(base):
    return _get(base, "/api/characters")


def search(base, query, character=None, work=None, scene=None, limit=20, web=False):
    return _get(base, "/api/search", {
        "q": query, "character": character, "work": work, "scene": scene,
        "limit": limit, "web": "true" if web else "false"})


def voice(base, character_id, work=None, scene=None, limit=20):
    data = _get(base, "/api/characters/" + quote(character_id, safe="") + "/voice",
                {"work": work, "scene": scene, "limit": limit})
    data["citations"] = [dict(character=s["character"], work=s["work"], scene=s["scene"], source=s["source"])
                          for s in data.get("samples", [])]
    data["rule"] = ("再現の根拠は samples の取得台詞に置く。"
                    "サンプルに無い人物・場面・感情の台詞は、推測と記して書く。")
    return data


def options():
    parser = argparse.ArgumentParser(prog="zenith-engine", description=__doc__)
    parser.add_argument("--base-url", help="既定は環境変数 ZENITH_ENGINE_URL、無ければ " + DEFAULT_URL)
    sub = parser.add_subparsers(dest="op", required=True)
    sub.add_parser("status", help="サービスの稼働と索引の規模")
    sub.add_parser("characters", help="索引のキャラ一覧（複数作品にまたがる同一キャラは1件）")
    a = sub.add_parser("search", help="話者帰属つき台詞の検索")
    a.add_argument("query")
    a.add_argument("--character", help="characterId または表示名で絞る")
    a.add_argument("--work")
    a.add_argument("--scene")
    a.add_argument("--limit", type=int, default=20)
    a.add_argument("--web", action="store_true", help="RustXNG の外部検索を別枠で併記する")
    a = sub.add_parser("voice", help="声プロファイルと再現用サンプルの取得")
    a.add_argument("character_id")
    a.add_argument("--work")
    a.add_argument("--scene")
    a.add_argument("--limit", type=int, default=20)
    return parser


def main(argv=None):
    a = options().parse_args(argv)
    base = base_url(a.base_url)
    try:
        if a.op == "status":
            result = status(base)
        elif a.op == "characters":
            result = characters(base)
        elif a.op == "search":
            result = search(base, a.query, a.character, a.work, a.scene, a.limit, a.web)
        else:
            result = voice(base, a.character_id, a.work, a.scene, a.limit)
    except ValueError as exc:
        print("zenith-engine: " + str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
