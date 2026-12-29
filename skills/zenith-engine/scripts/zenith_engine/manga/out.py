"""書き出し。Open Manga Name YAML（OMNY v10.31、MIT。https://github.com/sa-san10/nyamuru-manga-name-studio ）と、確認用の HTML。絵は描かない。"""
from html import escape
import json
from math import cos, sin, tau

from .book import CUTS, FACED

SHAPE = {"plain": "normal", "away": "normal", "heart": "thought", "shout": "flash", "roar": "uniflash", "whisper": "whisper", "weak": "wobbly", "tell": "caption", "sound": "handwritten"}


def yaml(value, deep=0):
    """入れ子は字下げ、値は JSON の書き方で出す。JSON の文字列と数は、そのまま YAML になる。"""
    pad = "  " * deep
    flat = lambda v: not isinstance(v, (dict, list)) or not v or all(not isinstance(x, (dict, list)) for x in (v.values() if isinstance(v, dict) else v))  # noqa: E731
    line = lambda v: json.dumps(v, ensure_ascii=False) if not isinstance(v, dict) else "{ " + ", ".join(f"{k}: {json.dumps(x, ensure_ascii=False)}" for k, x in v.items()) + " }" if v else "{}"  # noqa: E731
    out = []
    if isinstance(value, dict):
        for k, v in value.items():
            out += [f"{pad}{k}: {line(v)}"] if flat(v) else [f"{pad}{k}:", *yaml(v, deep + 1)]
    else:
        for v in value:
            if flat(v):
                out.append(f"{pad}- {line(v)}")
            else:
                inner = yaml(v, deep + 1)
                out += [f"{pad}- {inner[0].lstrip()}", *inner[1:]]
    return out


def omny(title, pages, laid):
    names, things, places = {}, {}, {}
    for p in (c for row in pages for c in row):
        for who in [*(w["name"] for w in p["who"]), *(s["who"] for s in p["says"] if s["who"])]:
            names[who] = 1
    for p in (c for row in pages for c in row):
        things.update((t, 1) for t in p["things"] if t not in names)
        places.update({p["place"]: 1} if p["place"] and p["place"] not in names else {})
    things = {t: 1 for t in things if t not in places}
    book = []
    for n, (row, done) in enumerate(zip(pages, laid), 1):
        rich, panels = 0, []
        for i, (p, c) in enumerate(zip(row, done), 1):
            back = p["back"]
            rich += back == 2
            back = 1 if back == 2 and rich > 2 else back    # 描き込む背景は、1頁に2コマまで
            box = {k: c[k] for k in "xywh"}
            item = dict(id=i, shape=dict(type="polygon", points=c["points"]) if "points" in c else dict(type="rect", **box), bg=back)
            item.update({"bleed": c["bleed"]} if c["bleed"] else {}, **({} if p["who"] else {"no_figures": True}))
            figures = [dict(name=f["name"], bbox={k: f[k] for k in "xywh"}, **({"size": {"waist": "waist-up", "bust": "bust-up"}.get(f["cut"], f["cut"])} if "cut" in f else {"object": True})) for f in c["figures"]]
            item.update({"figures": figures} if figures else {})
            assets = [a for a in dict.fromkeys([p["place"], *p["things"]]) if a in places or a in things]
            item.update({"assets": assets} if assets else {})
            item["bubbles"] = [dict(text=b["text"], **({"speaker": b["who"]} if b["who"] else {}), shape=SHAPE[b["how"]], **({"monologue": True} if b["how"] == "heart" else {}), **({"offscreen": True} if b["how"] == "away" else {}),
                                    bbox={k: b[k] for k in "xywh"}) for b in c["boxes"] if b["how"] != "sign"]
            signs = [dict(text=b["text"], bbox={k: b[k] for k in "xywh"}, orientation="horizontal") for b in c["boxes"] if b["how"] == "sign"]
            item.update({"screen_text": signs} if signs else {}, action=p["show"])
            panels.append(item)
        book.append(dict(page=n, canvas=dict(w=210, h=297, unit="mm"), panels=panels))
    doc = dict(schema_name="Nyamuru Data Model", schema_version=10.31,
               meta=dict(title=title, author="", format="モノクロ漫画", page_count=len(book), reading_direction="right-to-left", text_orientation="vertical", font="アンチック体", style_notes=[]), layout_spec="",
               setting=dict(location=next(iter(places), ""), time="", weather="", background=list(places), props=list(things), situation=""),
               characters=[dict(name=n, role="") for n in names],
               materials=[dict(key=k, type=kind, keywords=[k]) for rows, kind in ((places, "background"), (things, "prop")) for k in rows], pages=book)
    return "\n".join(yaml({"manga": doc})) + "\n"


# --- 確認用の HTML ---
def stand(ch, x, y):
    """縦書きの1字。書体の縦組の情報に頼らず、1字ずつ置く。"""
    if ch in "、。，．":
        x, y = x + 2.4, y - 2.2
    elif ch in "っゃゅょぁぃぅぇぉッャュョァィゥェォ":
        x, y = x + .5, y - .4
    turn = f' transform="rotate(90 {x:.1f} {y:.1f})"' if ch in "ー…‥―〜～（）「」『』【】＝=-" else ""
    return f'<text x="{x:.1f}" y="{y:.1f}"{turn}>{escape(ch)}</text>'


def bubble(b, faces):
    x, y, w, h = (b[k] for k in "xywh")
    cx, cy, how = x + w / 2, y + h / 2, b["how"]
    if how in ("tell", "sign"):
        body = f'<rect class="b" x="{x}" y="{y}" width="{w}" height="{h}"/>'
    elif how == "sound":
        body = ""
    elif how in ("shout", "roar"):
        points = " ".join(f"{cx + w / 2 * r * c:.1f},{cy + h / 2 * r * s:.1f}" for c, s, r in STAR)
        body = f'<polygon class="b{" loud" if how == "roar" else ""}" points="{points}"/>'
    else:
        body = f'<ellipse class="b{" soft" if how in ("whisper", "weak", "heart") else ""}" cx="{cx}" cy="{cy}" rx="{w / 2}" ry="{h / 2}"/>'
    if b["who"] in faces and how in ("plain", "shout", "roar", "whisper", "weak"):
        # しっぽは、枠から顔の手前まで。
        fx, fy = faces[b["who"]]
        dx, dy = fx - cx, fy - cy
        edge = 1 / max(.01, ((dx * 2 / w) ** 2 + (dy * 2 / h) ** 2) ** .5)
        if edge < .8:
            tip = min(.85, edge + 5 / max(1, (dx * dx + dy * dy) ** .5))
            body = f'<path class="tail" d="M{cx + dx * edge * .9:.1f} {cy + dy * edge * .9:.1f}L{cx + dx * tip:.1f} {cy + dy * tip:.1f}"/>' + body
    if how == "sign":
        words = "".join(f'<text class="w" x="{cx}" y="{cy + (n - (len(b["lines"]) - 1) / 2) * 5.5:.1f}">{escape(t)}</text>' for n, t in enumerate(b["lines"]))
    else:
        top = cy - max(map(len, b["lines"])) * 2 + 2
        words = "".join(stand(ch, cx + ((len(b["lines"]) - 1) / 2 - n) * 5.5, top + k * 4) for n, t in enumerate(b["lines"]) for k, ch in enumerate(t) if ch.strip())
        words = f'<g class="w{" fx" if how == "sound" else ""}">{words}</g>'
    return body + words


STAR = [(cos(tau * k / 28), sin(tau * k / 28), 1 if k % 2 == 0 else .86) for k in range(28)]


def body(f):
    x, y, w, h = (f[k] for k in "xywh")
    name = f'<text class="n" x="{x + w / 2}" y="{y + h - 1.5}" text-anchor="middle">{escape(f["name"])}</text>'
    if f.get("cut") not in FACED:
        return f'<rect class="f" x="{x}" y="{y}" width="{w}" height="{h}" rx="2"/>{name}' + (f'<text class="n" x="{x + w / 2}" y="{y + h / 2}" text-anchor="middle">{CUTS[f["cut"]]}</text>' if "cut" in f else "")
    if f["cut"] == "face":
        return f'<ellipse class="f" cx="{x + w / 2}" cy="{y + h / 2}" rx="{min(w / 2, h * .42):.1f}" ry="{h / 2}"/>{name}'
    head = min(w, h / 3) / 2
    cx, neck = x + w / 2, y + head * 2
    return f'<ellipse class="f" cx="{cx}" cy="{y + head}" rx="{head * .82:.1f}" ry="{head}"/><path class="f" d="M{x} {y + h}C{x} {neck + (h - 2 * head) * .15:.1f} {cx - head * .4:.1f} {neck + 1} {cx} {neck}C{cx + head * .4:.1f} {neck + 1} {x + w} {neck + (h - 2 * head) * .15:.1f} {x + w} {y + h}"/>{name}'


def sheet(n, row, done):
    out = [f'<svg viewBox="0 0 210 297" role="img" aria-label="{n}頁"><rect class="p" width="210" height="297"/>']
    for i, (p, c) in enumerate(zip(row, done), 1):
        points = c.get("points") or [[c["x"], c["y"]], [c["x"] + c["w"], c["y"]], [c["x"] + c["w"], c["y"] + c["h"]], [c["x"], c["y"] + c["h"]]]
        faces = {f["name"]: (f["x"] + f["w"] / 2, f["y"] + f["h"] / (3 if f["cut"] == "face" else 6)) for f in c["figures"] if f.get("cut") in FACED}
        out.append(f'<g><title>{n}頁{i}コマ：{escape(p["show"])}</title><polygon class="c bg{p["back"]}" points="{" ".join(f"{x},{y}" for x, y in points)}"/>' + "".join(map(body, c["figures"])) + "".join(bubble(b, faces) for b in c["boxes"]) + "</g>")
    return "".join(out) + "</svg>"


STYLE = """body{margin:0;background:#dfe3e6;color:#1c2226;font:15px/1.7 "Hiragino Sans","Noto Sans CJK JP","Noto Sans JP","Yu Gothic",sans-serif}
main{max-width:1180px;margin:0 auto;padding:28px 20px 60px}h1{font-size:22px;margin:0 0 4px}header p{margin:0 0 24px}
section{margin:0 0 36px}.s{display:flex;flex-direction:row-reverse;justify-content:center;gap:2px}.s>figure{flex:0 1 50%;margin:0;min-width:0}svg{display:block;width:100%;height:auto}
ol{margin:12px 0 0;padding:0 0 0 1.6em;columns:2;column-gap:36px;font-size:14px}li{break-inside:avoid;margin:0 0 4px}h2{font-size:15px;margin:14px 0 0}aside{background:#fff;padding:14px 20px;margin:0 0 28px}aside ul{margin:4px 0 0;padding-left:1.3em}
.p{fill:#fff}.c{fill:#fff;stroke:#111;stroke-width:.9;stroke-linejoin:miter}.bg1{fill:#f1f3f4}.bg2{fill:#dde2e5}.f{fill:#fff;stroke:#7c878e;stroke-width:.4}.n{font-size:3.4px;fill:#46525a}
.b{fill:#fff;stroke:#111;stroke-width:.45}.loud{stroke-width:1}.soft{stroke-dasharray:1.4 .9}.tail{stroke:#111;stroke-width:.6}.w{font-size:4px;fill:#111;text-anchor:middle;dominant-baseline:central}.fx{font-weight:700}
@media(max-width:640px){.s{flex-direction:column}.s>figure{flex:none}.s>.blank{display:none}ol{columns:1}}@media print{body{background:#fff}section{break-inside:avoid}}"""


def html(title, pages, laid, found=()):
    """見開きで並べる。1頁は左に1枚だけ来る。"""
    out = [f'<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{escape(title)}　ネーム</title><style>{STYLE}</style></head><body><main>',
           f"<header><h1>{escape(title)}</h1><p>ネーム {len(pages)}頁。右の頁から、右上のコマから読む。</p></header>"]
    if found:
        out.append("<aside><strong>読み直す所</strong><ul>" + "".join(f"<li>{escape(f['where'])}：{escape(f['title'])}。{escape(f['fix'])}</li>" for f in found) + "</ul></aside>")
    for first in [1, *range(2, len(pages) + 1, 2)]:
        pair = [first] if first == 1 else [n for n in (first, first + 1) if n <= len(pages)]
        figures = "".join(f"<figure>{sheet(n, pages[n - 1], laid[n - 1])}</figure>" for n in pair)
        blank = '<figure class="blank"></figure>'
        notes = "".join(f"<h2>{n}頁</h2><ol>" + "".join(f"<li>{escape(p['show'])}{'（めくる：' + escape(p['hook']) + '）' if p['hook'] else ''}</li>" for p in pages[n - 1]) + "</ol>" for n in pair)
        out.append(f'<section><div class="s">{blank + figures if first == 1 else figures + blank if len(pair) == 1 else figures}</div>{notes}</section>')
    return "\n".join([*out, "</main></body></html>"]) + "\n"
