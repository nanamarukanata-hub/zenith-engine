"""手元の検索（RustXNG）。SearXNG と同じ `GET /search?q=…&format=json` で尋ねる。

外の結果は参考で、台詞や設定の根拠にはしない。届かない時は空を返し、台詞の検索は止めない。
"""
import json
import os
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

BASE, WAIT, LIMIT = "http://127.0.0.1:29483", 5, 4 * 1024 * 1024
NOTE = "web は RustXNG 経由の外部検索結果であり、索引の根拠ではない。再現の根拠は hits の取得台詞に置く。"


class Stay(HTTPRedirectHandler):
    """頼んだ先から、別の所へ送られない。"""

    def redirect_request(self, *_):
        return None


def base():
    return (os.environ.get("RUSTXNG_URL") or BASE).rstrip("/")


def enabled():
    return (os.environ.get("RUSTXNG_ENABLED") or "true").strip().lower() not in ("false", "0", "no", "off")


def search(query, limit=20):
    """(結果, 断り書き)。結果は title・url・content。"""
    if not enabled():
        return [], NOTE + "いまは使わない設定（RUSTXNG_ENABLED）。"
    try:
        if urlsplit(base()).scheme not in ("http", "https"):
            raise ValueError("http か https の場所を書く")
        with build_opener(ProxyHandler({}), Stay()).open(f"{base()}/search?{urlencode(dict(q=query, format='json'))}", timeout=WAIT) as reply:
            raw = reply.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError("返事が大きすぎる")
        rows = json.loads(raw.decode("utf-8")).get("results")
        found = [{k: r[k] if isinstance(r.get(k), str) else "" for k in ("title", "url", "content")} for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
    except (OSError, ValueError, AttributeError) as error:
        return [], NOTE + f"RustXNG（{base()}）から結果を受け取れなかった（{type(error).__name__}）。"
    return [r for r in found if linked(r["url"])][:max(1, limit)], NOTE


def linked(url):
    try:
        return urlsplit(url).scheme in ("http", "https")
    except ValueError:
        return False
