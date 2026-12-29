"""縦書きの EPUB 3。W3C の仕様に沿い、外部のソフトを使わずに組む。"""
from datetime import datetime, timezone
from html import escape
import re
from uuid import NAMESPACE_URL, uuid5
import zipfile

from ..base import require

IMAGES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".svg": "image/svg+xml"}
CSS = """@charset "UTF-8";
html { %(mode)s }
body { margin: 0; font-family: serif; line-height: 1.75; text-align: justify; line-break: strict; }
p { margin: 0; }
h1 { font-size: 1.25em; font-weight: normal; margin-block: 1em 3em; margin-inline-start: 2em; break-after: avoid; }
.title h1 { font-size: 1.7em; margin-block: 3em 1em; }
.title p { margin-inline-start: 6em; }
.break { margin-block: 1.75em; padding-inline-start: 4em; }
.dots { font-style: normal; -epub-text-emphasis-style: filled sesame; -webkit-text-emphasis-style: filled sesame; text-emphasis-style: filled sesame; }
.tcy { -epub-text-combine: horizontal; -webkit-text-combine: horizontal; text-combine-upright: all; }
.colophon { font-size: .85em; }
.cover { margin: 0; text-align: center; writing-mode: horizontal-tb; -epub-writing-mode: horizontal-tb; -webkit-writing-mode: horizontal-tb; }
.cover img { max-width: 100%%; max-height: 100vh; }
nav ol { list-style: none; margin: 0; padding: 0; }
nav a { color: inherit; text-decoration: none; }
"""
TATE = "writing-mode: vertical-rl; -epub-writing-mode: vertical-rl; -webkit-writing-mode: vertical-rl;"
MARKS = re.compile(r"《《([^《》\n]+)》》|[｜|]([^｜|《》\n]{1,40})《([^《》\n]+)》|([一-龠々〆ヶ]+)《([^《》\n]+)》|(?<![0-9A-Za-z.])([0-9]{2}|[!?]{2})(?![0-9A-Za-z.])|([！？]{2})|([&<>])")


def inline(text, tate=True):
    """ルビ・傍点・縦中横を HTML にする。"""
    def swap(m):
        dots, base, ruby, kanji, reading, two, wide, special = m.groups()
        if dots:
            return f'<em class="dots">{inline(dots, tate)}</em>'
        if base or kanji:
            return f"<ruby>{escape(base or kanji)}<rp>（</rp><rt>{escape(ruby or reading)}</rt><rp>）</rp></ruby>"
        if two or wide:
            pair = two or wide.translate({0xFF01: "!", 0xFF1F: "?"})
            return f'<span class="tcy">{escape(pair)}</span>' if tate else m[0]
        return escape(special)
    return MARKS.sub(swap, text)


def page(title, body, kind, language, css="style.css"):
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE html>\n<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="{language}" xml:lang="{language}">\n'
            f'<head><meta charset="UTF-8"/><title>{escape(title)}</title><link rel="stylesheet" type="text/css" href="{css}"/></head>\n<body class="{kind}">\n{body}\n</body>\n</html>\n')


def paragraphs(body, tate):
    return "\n".join(f"<p>{inline(line, tate)}</p>" if line.strip() else "<p><br/></p>" for line in body.split("\n"))


def epub(work, chapters, target, cover=None, tate=True, now=None):
    """target へ1冊を書き、入れたファイルの数を返す。"""
    config, now = work.config, now or datetime.now(timezone.utc)
    title, author, language = config["title"], config.get("author", ""), config.get("language", "ja")
    # 版を重ねても同じ本だと分かるよう、作品が始まった時の記録から番号を作る。
    first = work.journal.rows[0]
    code = config.get("identifier") or "urn:uuid:" + str(uuid5(NAMESPACE_URL, f"zenith:{title}:{first['op']}:{first['id']}:{first['on']}:{first.get('canon', '')}"))
    files, items, spine, nav = {}, [], [], []

    def add(name, data, media, prop="", linear=True, show=None):
        files["OEBPS/" + name] = data
        key = re.sub(r"\W", "-", name)
        items.append(f'<item id="{key}" href="{name}" media-type="{media}"' + (f' properties="{prop}"' if prop else "") + "/>")
        if media == "application/xhtml+xml" and prop != "nav":
            spine.append(f'<itemref idref="{key}"' + ("" if linear else ' linear="no"') + "/>")
        if show:
            nav.append((name, show))

    html = "application/xhtml+xml"
    add("style.css", CSS % dict(mode=TATE if tate else "writing-mode: horizontal-tb;"), "text/css")
    if cover:
        kind = IMAGES.get(cover.suffix.lower())
        require(kind, f"{cover}：表紙は {'・'.join(IMAGES)}")
        name = "cover" + cover.suffix.lower()
        add(name, cover.read_bytes(), kind, "cover-image")
        add("cover.xhtml", page("表紙", f'<section epub:type="cover" class="cover"><img src="{name}" alt="{escape(title)} 表紙"/></section>', "cover", language), html, show="表紙")
    add("title.xhtml", page(title, f'<section epub:type="titlepage"><h1>{inline(title, tate)}</h1>\n<p>{escape(author)}</p></section>', "title", language), html, show="扉")
    contents = "nav.xhtml"
    for chapter in chapters:
        parts = '\n<p class="break">＊</p>\n'.join(paragraphs(body, tate) for _, body in chapter.scenes)
        add(f"c{chapter.number:03}.xhtml", page(chapter.title, f'<section epub:type="chapter"><h1>{inline(chapter.title, tate)}</h1>\n{parts}</section>', "chapter", language), html, show=chapter.title)
    made = f"{now.year}年{now.month}月{now.day}日"
    lines = [title, f"著者　{author}" if author else "", f"発行　{config['publisher']}" if config.get("publisher") else "", f"作成　{made}"]
    add("colophon.xhtml", page("奥付", '<section epub:type="colophon">\n' + "\n".join(f"<p>{inline(x, tate)}</p>" for x in lines if x) + "\n</section>", "colophon", language), html, show="奥付")
    rows = "\n".join(f'<li><a href="{name}">{inline(show, tate)}</a></li>' for name, show in nav)
    start = f"c{chapters[0].number:03}.xhtml"
    add(contents, page("目次", f'<nav epub:type="toc" id="toc"><h1>目次</h1>\n<ol>\n{rows}\n</ol></nav>\n<nav epub:type="landmarks" hidden="hidden"><h2>案内</h2><ol><li><a epub:type="toc" href="{contents}">目次</a></li>'
                       f'<li><a epub:type="bodymatter" href="{start}">本文</a></li></ol></nav>', "toc", language), html, "nav")
    spine.insert(2 if cover else 1, '<itemref idref="nav-xhtml"/>')
    facts = ['<meta property="schema:accessMode">textual</meta>', '<meta property="schema:accessModeSufficient">textual</meta>', '<meta property="schema:accessibilityFeature">tableOfContents</meta>',
             '<meta property="schema:accessibilityFeature">readingOrder</meta>', '<meta property="schema:accessibilityHazard">none</meta>']
    if cover:
        facts += ['<meta property="schema:accessMode">visual</meta>', '<meta property="schema:accessibilityFeature">alternativeText</meta>']
    if tate:
        # Kindle は、この古い書き方の指定で縦書きと右開きを決める。
        facts.append('<meta name="primary-writing-mode" content="vertical-rl"/>')
    who = f'<dc:creator id="author">{escape(author)}</dc:creator><meta refines="#author" property="role" scheme="marc:relators">aut</meta>\n' if author else ""
    who += f"<dc:publisher>{escape(config['publisher'])}</dc:publisher>\n" if config.get("publisher") else ""
    package = (f'<?xml version="1.0" encoding="UTF-8"?>\n<package xmlns="http://www.idpf.org/2007/opf" version="3.0" xml:lang="{language}" unique-identifier="book-id">\n'
               f'<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n<dc:identifier id="book-id">{escape(code)}</dc:identifier>\n<dc:title>{escape(title)}</dc:title>\n<dc:language>{language}</dc:language>\n{who}'
               f'<meta property="dcterms:modified">{now.strftime("%Y-%m-%dT%H:%M:%SZ")}</meta>\n' + "\n".join(facts) + "\n</metadata>\n<manifest>\n" + "\n".join(items)
               + f'\n</manifest>\n<spine page-progression-direction="{"rtl" if tate else "ltr"}">\n' + "\n".join(spine) + "\n</spine>\n</package>\n")
    target.parent.mkdir(parents=True, exist_ok=True)
    stamp = (max(1980, now.year), now.month, now.day, now.hour, now.minute, now.second)
    with zipfile.ZipFile(target, "w") as book:
        def store(name, data, pack=zipfile.ZIP_DEFLATED):
            info = zipfile.ZipInfo(name, stamp)
            info.compress_type, info.external_attr = pack, 0o644 << 16
            book.writestr(info, data)
        # 最初の1件は、圧縮しない mimetype でなければならない。
        store("mimetype", "application/epub+zip", zipfile.ZIP_STORED)
        store("META-INF/container.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
              '<rootfile full-path="OEBPS/package.opf" media-type="application/oebps-package+xml"/></rootfiles></container>\n')
        store("OEBPS/package.opf", package)
        for name, data in files.items():
            store(name, data)
    return len(files) + 3
