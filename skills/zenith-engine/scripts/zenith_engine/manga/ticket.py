"""小説の本文から、ネームを頼む票を作る。"""
from ..base import section
from ..check import rating
from ..direct.tickets import FENCE, lines
from ..lang.text import Page


def guess(source):
    """頁数の目安。台詞は1頁に100字ほど、地の文は絵になるので1頁に350字ほど。"""
    page = Page(source)
    said = sum(len(p.text) for p in page.pieces if p.kind == "say")
    return max(2, round(max(said / 100, len(source) / 350)))


def write(source, count=None, work=None, card=None):
    out = ["# ネームを切る", "", f"あなたは、商業の漫画で、小説の漫画化を手がけてきたネーム作家です。絵は描きません。{FENCE}",
           "", f"頁数：{count}頁ちょうど。" if count else f"頁数：{guess(source)}頁ほど。話の区切りの良い所で終える。"]
    if work:
        people = [f"{work.name(w)}　" + "　".join(f"{k}：{v}" for k, v in work.people[w].get("look", {}).items()) for w in card["cast"]]
        out += lines("人物。name には、この名前を使う", people)
        out += lines("範囲", rating.bounds(work, card["cast"])) if "rating" in work.config else []
    for title in ("割り方", "絵と字"):
        out += [f"\n## {title}", "", section("manga", title)]
    out += ["\n## 元の話", "", "<元の話>", source.strip("\n"), "</元の話>", "\n## 返す形", "", section("manga", "返す形")]
    return "\n".join(out) + "\n"
