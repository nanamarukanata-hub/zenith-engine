"""取ってきた頁を、行番号で指せる本文にする。要約はしない。

ルビの読みは落とし、献立（ナビ）と枠は外す。リンクは本文に混ぜず、どの行にあったかと一緒に別に持つ。引用が、リンクの所で切れないように。
"""
import codecs
from html.parser import HTMLParser
import os
import re
import shutil
import subprocess
import tempfile
from urllib.parse import urljoin, urlsplit

from ..base import ZenithError, require

LEAST = 200         # これより短い頁は、中身が画像か、開くのに操作が要る
DROP = {"script", "style", "noscript", "svg", "template", "iframe", "select", "button"}
MAIN, EDGE = {"main", "article"}, {"nav", "header", "footer", "aside"}
BLOCK = {"p", "div", "section", "li", "tr", "br", "hr", "pre", "blockquote", "table", "ul", "ol", "dl", "dt", "dd", "figure", "figcaption", "title", "body", *MAIN, *EDGE}
HEADS = {f"h{n}": "#" * n + " " for n in range(1, 7)}
DATES = {"article:published_time", "datepublished", "date", "dc.date", "dcterms.date", "dc.date.issued", "pubdate", "citation_publication_date", "citation_date"}
EDITED = {"article:modified_time", "datemodified", "og:updated_time", "last-modified"}
SMALL = re.compile(r"\[[^\]]{1,8}\]")         # 「[編集]」のような、操作だけの行
# 目に見えない字。引用の照合を狂わせ、読む人に見えない命令を隠す所にもなる。
UNSEEN = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u00ad\u200b\u200e\u200f\u202a-\u202e\u2060-\u2069\ufeff\U000e0000-\U000e007f]")
CODES = {codecs.lookup(n).name for n in "utf-8 utf-16 utf-16-le utf-16-be cp932 shift_jis euc_jp iso2022_jp gb2312 gbk gb18030 big5 euc_kr cp949 latin-1 iso8859_2 iso8859_15 cp1250 cp1251 cp1252 koi8_r".split()}
ALIAS = {"shift_jis": "cp932", "shift-jis": "cp932", "sjis": "cp932", "x-sjis": "cp932", "windows-31j": "cp932"}
WALL = re.compile("ログインが必要|ログインしてください|会員登録が必要|会員限定|アクセスが拒否|アクセスできません|(?:ページ|頁|記事)(?:が|は)(?:見つかりません|存在しません)|お探しのページ|しばらくお待ちください|JavaScript ?を有効|"
                  "page not found|404 not found|access denied|just a moment|verify (?:that )?you are (?:a )?human|not a (?:ro)?bot|enable javascript|(?:sign|log) in to continue|captcha", re.I)


class Page(HTMLParser):
    """行は [本文, 中心の中か, 枠の中か, リンクだけか]、リンクは [URL, 文字, 行の番号]。"""

    def __init__(self, url):
        super().__init__(convert_charrefs=True)
        self.url, self.rows, self.links, self.title, self.date, self.edited, self.site = url, [], [], "", "", "", ""
        self._gone, self._main, self._edge, self._ruby, self._buf, self._a, self._in, self._said = None, 0, 0, False, [], None, False, 0

    def _flush(self):
        line = " ".join(UNSEEN.sub("", "".join(self._buf)).split())
        self._buf = []
        if line.strip("#｜ ") and not SMALL.fullmatch(line):
            self.rows.append([line, self._main > 0, self._edge > 0, len(line) <= 30 and self._said >= 0.9 * len(line)])
        self._said = 0

    def _close(self):
        if self._a:
            href, said = self._a[0], " ".join("".join(self._a[1]).split())
            self._a = None
            if said:
                self._said += len(said)
                self.links.append([href, said[:200], len(self.rows)])

    def handle_starttag(self, tag, attrs):
        if self._gone:
            self._gone[1] += tag == self._gone[0]
            return
        if tag in DROP:
            self._gone = [tag, 1]
        elif tag in ("rt", "rp"):
            self._ruby = True
        elif tag == "rb":
            self._ruby = False
        elif tag == "meta":
            self._meta({k: v or "" for k, v in attrs})
        elif tag == "a":
            self._close()
            href = (dict(attrs).get("href") or "").strip()
            if href and not href.startswith("#"):
                try:
                    href = urljoin(self.url, href)
                    self._a = [href, []] if urlsplit(href).scheme in ("http", "https") else None
                except ValueError:
                    pass
        elif tag in ("td", "th"):
            self._buf += [" ｜ "] if self._buf else []
        elif tag in BLOCK or tag in HEADS:
            self._flush()
            self._main += tag in MAIN
            self._edge += tag in EDGE and (tag == "nav" or not self._main)
            self._in = tag == "title"
            self._buf += [HEADS[tag]] if tag in HEADS else []
        elif tag == "time" and not self.date and "datePublished" in (dict(attrs).get("itemprop") or ""):
            self.date = day(dict(attrs).get("datetime") or "")

    def handle_endtag(self, tag):
        if self._gone:
            self._gone[1] -= tag == self._gone[0]
            if not self._gone[1]:
                self._gone = None
        elif tag in ("rt", "rp", "ruby"):
            self._ruby = False
        elif tag == "a":
            self._close()
        elif tag == "title" and self._in:
            self.title, self._buf, self._in = self.title or " ".join("".join(self._buf).split()), [], False
        elif tag in BLOCK or tag in HEADS:
            self._flush()
            if tag in MAIN:
                self._main = max(0, self._main - 1)
            elif tag in EDGE:
                self._edge = max(0, self._edge - 1)

    def handle_data(self, data):
        if self._gone or self._ruby:
            return
        self._buf.append(data)
        if self._a:
            self._a[1].append(data)

    def _meta(self, a):
        name, said = (a.get("property") or a.get("name") or a.get("itemprop") or "").lower(), a.get("content", "").strip()
        if name == "og:title":
            self.title = said or self.title
        elif name == "og:site_name":
            self.site = said
        elif name in DATES and not self.date:
            self.date = day(said)
        elif name in EDITED:
            self.edited = day(said)

    def _menus(self):
        """リンクだけの短い行が、8つ以上続く所。言語の一覧や献立なので、本文には出さない。リンクは残す。"""
        out, run = set(), []
        for n, r in enumerate([*self.rows, ["", 0, 0, False]]):
            if r[3]:
                run.append(n)
            else:
                out.update(run if len(run) >= 8 else ())
                run = []
        return out

    def body(self):
        """(本文, リンク)。中心（main・article）に中身があればそこだけ、無ければ枠の外、それも無ければ全部。"""
        self._close()
        self._flush()
        for keep in (lambda r: r[1] and not r[2], lambda r: not r[2], lambda r: True):
            if sum(len(r[0]) for r in self.rows if keep(r)) >= LEAST * 2:
                break
        lines, where, menu = [], {}, self._menus()
        for n, r in enumerate(self.rows):
            if n in menu:
                where[n] = max(1, len(lines))
            elif keep(r):
                lines += [""] if r[0].startswith("#") and lines else []
                lines.append(r[0])
                where[n] = len(lines)
        return "\n".join(lines), [dict(url=u, text=t, line=where[n]) for u, t, n in self.links if n in where]


def day(value):
    """書かれた日。年、年と月、年月日のどこまで分かるか。"""
    m = re.search(r"((?:1[5-9]|20)\d\d)(?:[-/.年]\s?(\d{1,2})(?!\d)(?:[-/.月]\s?(\d{1,2})(?!\d))?)?", value)
    return "-".join(x.zfill(2) for x in m.groups() if x) if m else ""


def decode(body, kind=""):
    """書かれている文字コードで読む。名乗りは嘘のこともあるので、化けずに読めるかで決める。"""
    for mark, code in ((codecs.BOM_UTF8, "utf-8-sig"), (codecs.BOM_UTF16_LE, "utf-16"), (codecs.BOM_UTF16_BE, "utf-16")):
        if body.startswith(mark):
            return body.decode(code, "replace")
    said = re.findall(r"charset\s*=\s*[\"']?([\w.:-]+)", kind, re.I) + [x.decode() for x in re.findall(rb"charset\s*=\s*[\"']?([\w.:-]+)", body[:4096], re.I)]
    tried = []
    for name in ["utf-8", *(ALIAS.get(n.lower(), n) for n in said), "cp932", "euc_jp"]:
        try:
            code = codecs.lookup(name).name
            if code in CODES and code not in tried:
                tried.append(code)
                return body.decode(code)
        except (LookupError, UnicodeError):
            pass
    return min((body.decode(code, "replace") for code in tried), key=lambda t: t.count("\ufffd"))


def pdf(body):
    """PDF の文字。pdftotext がある機械でだけ読める。"""
    tool = shutil.which("pdftotext")
    require(tool, "PDF を読む道具（pdftotext）が無い。文字を写したファイルを作り、`zenith dig add` で入れる")
    handle, name = tempfile.mkstemp(suffix=".pdf")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(body)
        run = subprocess.run([tool, "-enc", "UTF-8", name, "-"], capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        raise ZenithError("PDF を読めない") from None
    finally:
        os.unlink(name)
    pages = run.stdout.decode("utf-8", "replace").split("\f")
    return "\n".join(f"# {n}頁\n{p.strip()}" for n, p in enumerate(pages, 1) if p.strip())


def tidy(text):
    return re.sub(r"\n{3,}", "\n\n", "\n".join(UNSEEN.sub("", line).strip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"))).strip() + "\n"


def convert(body, kind="", url="", least=LEAST):
    """→ dict(text, title, date, site, links)。断りの画面と、中身の無い頁は、資料にしない。"""
    out = dict(title="", date="", edited="", site=urlsplit(url).hostname or "", links=[])
    if body[:5] == b"%PDF-":
        out["text"] = tidy(pdf(body))
    else:
        raw = decode(body, kind)
        require("\x00" not in raw[:1000], "文字の頁ではない")
        if "html" in kind.lower() or re.match(r"\s*<", raw):
            page = Page(url)
            page.feed(raw)
            page.close()
            text, out["links"] = page.body()
            told = {k: day(v) for k, v in reversed(re.findall(r'"date(Published|Modified)"\s*:\s*"([^"]+)"', raw))}
            out |= dict(text=tidy(text), title=page.title, date=page.date or told.get("Published", ""), edited=page.edited or told.get("Modified", ""), site=page.site or out["site"])
        else:
            out["text"] = tidy(raw)
    text = out["text"]
    out["title"] = UNSEEN.sub("", out["title"] or next((x.lstrip("# ") for x in text.split("\n") if x.strip()), ""))[:120]
    wall = WALL.search(out["title"]) or WALL.search(text[:800]) if len(text) < 1500 else None
    require(not wall, f"中身ではなく、断りの画面が返ってきた（{wall[0] if wall else ''}）")
    require(len(text.strip()) >= least, f"本文が短すぎる（{len(text)}字）。中身が画像か、開くのに操作が要る頁")
    return out
