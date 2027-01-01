"""頁を取ってくる。手元や内側の機械へは、転送されてもつながない。

名前を引いた先を確かめ、その番地へじかにつなぐ。確かめた後で引き先を変えられても、別の所へは行かない。
"""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import gzip
from http.client import HTTPConnection, HTTPException, HTTPSConnection
import io
from ipaddress import IPv4Address, ip_address, ip_network
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import quote, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPHandler, HTTPSHandler, ProxyHandler, Request, build_opener, getproxies, proxy_bypass
import zlib

from ..base import ZenithError, require
from ..connect.web import Stay

LIMIT, WAIT, HOPS, GAP = 12 * 1024 * 1024, 30, 6, 0.5
HEAD = {"User-Agent": "Mozilla/5.0 (compatible; ZENITH-Engine)", "Accept": "text/html,text/plain,application/pdf,*/*;q=0.5", "Accept-Language": "ja,en;q=0.7", "Accept-Encoding": "gzip"}
NAT64 = ip_network("64:ff9b::/96")
MOVED, BUSY = (301, 302, 303, 307, 308), (429, 503)
WHY = {401: "見るのに許しが要る頁", 402: "有料の頁", 403: "見るのを断られた", 404: "頁が無い", 410: "頁が消えている", 429: "混んでいて断られた。時間を置く", 451: "法律の都合で見られない"}

STRANGE = set()     # Python が証明書を確かめられなかった機械


def outside(address):
    """インターネット側の番地か。IPv6 に包んだ IPv4 は、中の番地で決める。"""
    ip = ip_address(address.partition("%")[0])
    if ip in NAT64:
        ip = IPv4Address(int(ip) & 0xFFFFFFFF)
    return ip.is_global and not (ip.is_multicast or ip.is_reserved or getattr(ip, "is_site_local", False))


def lookup(host, port):
    """名前 → 番地。IPv4 を先にする。経路の無い IPv6 で、待たされないように。"""
    return sorted(dict.fromkeys(row[4][0] for row in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)), key=lambda a: ":" in a)


def checked(host, port):
    found = lookup(host, port)
    require(found and all(map(outside, found)), f"{host}：手元や内側の機械なので、つながない")
    return found


def dial(host, port, wait):
    """確かめた番地へ、そのままつなぐ。証明書は、名前のほうで確かめられる。"""
    found, last = checked(host, port), None
    for n, address in enumerate(found):
        try:
            made = socket.create_connection((address, port), wait if n == len(found) - 1 else min(wait, 5))
            made.settimeout(wait)
            return made
        except OSError as error:
            last = error
    raise last


def pinned(kind):
    class Pinned(kind):
        def __init__(self, *args, **kw):
            super().__init__(*args, **kw)
            self._create_connection = lambda at, wait, *_: dial(*at, wait)
    return Pinned


class Http(HTTPHandler):
    def http_open(self, request):
        return self.do_open(pinned(HTTPConnection), request)


class Https(HTTPSHandler):
    def https_open(self, request):
        return self.do_open(pinned(HTTPSConnection), request, context=trust())


@lru_cache(maxsize=1)
def trust():
    return ssl.create_default_context()


@lru_cache(maxsize=2)
def opener(through):
    """through は、利用者の機械が決めた中継（プロキシ）を通るか。"""
    return build_opener(ProxyHandler() if through else ProxyHandler({}), Stay(), *(() if through else (Http(), Https(context=trust()))))


def target(url):
    """(送れる形の URL, 機械の名前, 口)。"""
    try:
        at = urlsplit(url.strip())
        host, port = at.hostname or "", at.port or (443 if at.scheme == "https" else 80)
        name = host if ":" in host else host.encode("idna").decode("ascii")
    except (ValueError, UnicodeError):
        raise ZenithError(f"{url}：URL として読めない") from None
    require(at.scheme in ("http", "https") and name, f"{url}：http か https の URL を書く")
    require(not at.username and not at.password, f"{name}：名前や合言葉の入った URL は使わない")
    spot = (f"[{name}]" if ":" in name else name) + (f":{at.port}" if at.port else "")
    safe = "%/:=&?~+!$,;'@()*[]|"
    return urlunsplit((at.scheme, spot, quote(at.path or "/", safe), quote(at.query, safe), "")), name, port


def proxied(url, host):
    return urlsplit(url).scheme in getproxies() and not proxy_bypass(host)


def drain(reply, until):
    """大きすぎる物、遅すぎる物、途中で切れた物は、受け取らない。"""
    out = io.BytesIO()
    while part := reply.read(65536):
        out.write(part)
        require(out.tell() <= LIMIT, f"{LIMIT // 1048576}MB を超えている")
        require(time.monotonic() < until, "時間がかかりすぎる")
    require(not getattr(reply, "length", 0), "途中で切れた")
    body = out.getvalue()
    if body[:2] == b"\x1f\x8b":
        try:
            body = gzip.GzipFile(fileobj=io.BytesIO(body)).read(LIMIT + 1)
        except (OSError, EOFError, zlib.error):
            raise ZenithError("圧縮が壊れている") from None
        require(len(body) <= LIMIT, f"ほどくと {LIMIT // 1048576}MB を超える")
    return body


def helper():
    """機械に付いている curl。Windows では、OS の証明書を使う物を先に選ぶ。"""
    own = Path(os.environ.get("SystemRoot", ""), "System32", "curl.exe")
    return str(own) if os.name == "nt" and own.is_file() else shutil.which("curl")


def by_helper(url, host, port, wait):
    """Windows の Python は、まだ使ったことのない証明書の親を知らず、役所の頁などを断る。

    その時だけ、機械に付いている curl に、確かめた同じ番地へ取りに行かせる。証明書は、curl が OS の物で確かめる。転送はたどらせない。
    """
    tool = helper()
    require(tool, "証明書を確かめられない")
    spots = ",".join(f"[{a}]" if ":" in a else a for a in checked(host, port))
    with tempfile.TemporaryDirectory() as box:
        kept = Path(box) / "body"
        run = subprocess.run([tool, "-q", "-g", "-sS", "--proto", "=http,https", "--noproxy", "*", "--resolve", f"{host}:{port}:{spots}", "--max-time", str(max(1, int(wait))), "--max-filesize", str(LIMIT),
                              *(x for k, v in HEAD.items() if k != "Accept-Encoding" for x in ("-H", f"{k}: {v}")), "-o", str(kept), "-w", "%{http_code}\n%{content_type}\n%{redirect_url}", url],
                             capture_output=True, timeout=wait + 5)
        require(run.returncode == 0, "証明書を確かめられない" if run.returncode in (35, 51, 58, 60, 77) else "つながらない")
        code, kind, to = (run.stdout.decode("utf-8", "replace").split("\n") + ["", ""])[:3]
        body = kept.read_bytes() if kept.is_file() else b""
    require(len(body) <= LIMIT, f"{LIMIT // 1048576}MB を超えている")
    return int(code), kind, to, "", body


def ask(url, host, port, until):
    """1回だけ尋ねる。→ (番号, 種類, 転送先, 待つ秒, 中身)"""
    through, left = proxied(url, host), until - time.monotonic()
    require(left > 0, "時間がかかりすぎる")
    if through:
        try:
            checked(host, port)
        except OSError:
            pass                            # 名前は、中継の機械が引く
    elif host in STRANGE:
        return by_helper(url, host, port, left)
    try:
        with opener(through).open(Request(url, headers=HEAD), timeout=min(left, 15)) as reply:
            return 200, reply.headers.get("Content-Type", ""), "", "", drain(reply, until)
    except HTTPError as error:
        with error:
            return error.code, "", error.headers.get("Location") or "", error.headers.get("Retry-After") or "", b""
    except (OSError, HTTPException) as error:
        why = getattr(error, "reason", None) or error
        if isinstance(why, ssl.SSLCertVerificationError) and not through:
            STRANGE.add(host)
            return by_helper(url, host, port, left)
        raise ZenithError("時間がかかりすぎる" if isinstance(why, TimeoutError) else "その名前の機械が無い" if isinstance(why, socket.gaierror) else f"つながらない（{type(why).__name__}）") from None


def fetch(url, wait=WAIT):
    """(中身, 種類, 着いた URL)。転送は、1つずつ行き先を確かめてたどる。"""
    until, again = time.monotonic() + wait, 1
    for _ in range(HOPS):
        url, host, port = target(url)
        try:
            code, kind, to, rest, body = ask(url, host, port, until)
        except subprocess.TimeoutExpired:
            raise ZenithError(f"{host}：時間がかかりすぎる") from None
        except ZenithError as error:
            raise ZenithError(str(error) if str(error).startswith(host) else f"{host}：{error}") from None
        if code == 200:
            return body, kind, url
        if code in MOVED and to:
            try:
                to = to.encode("latin-1").decode("utf-8")
            except UnicodeError:
                pass
            url = urljoin(url, to)
        elif code in BUSY and again:
            again -= 1
            time.sleep(min(int(rest) if rest.isdigit() else 2, 10, max(0, until - time.monotonic())))
        else:
            old = f"。保存版があるかもしれない：https://web.archive.org/web/2id_/{url}" if code in (404, 410) else ""
            raise ZenithError(f"{host}：{WHY.get(code, '受け取れない')}（{code}）{old}")
    raise ZenithError(f"{url}：転送が多すぎる")


def fetch_all(urls, take=fetch):
    """[(URL, 結果か誤り)]。違う機械へは同時に、同じ機械へは間を置いて順に行く。"""
    groups, out = {}, {}
    for url in dict.fromkeys(urls):
        groups.setdefault(urlsplit(url).netloc.lower(), []).append(url)

    def visit(group):
        for n, url in enumerate(group):
            if n:
                time.sleep(GAP)
            try:
                out[url] = take(url)
            except ZenithError as error:
                out[url] = error

    with ThreadPoolExecutor(min(6, len(groups) or 1)) as pool:
        list(pool.map(visit, groups.values()))
    return [(url, out[url]) for url in dict.fromkeys(urls)]
