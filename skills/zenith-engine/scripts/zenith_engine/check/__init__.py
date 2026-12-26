"""稿の検査。機械で分かることと、確かめる役の照合を合わせて、確定してよいかを決める。"""
from ..lang.lexicon import Lexicon
from ..lang.speakers import attribute
from ..lang.text import Page
from ..store.view import View
from . import alibi, habit, lore, secrets, style, voice, world
from .rules import RULES, make  # noqa: F401

ORDER = {"error": 0, "warn": 1, "note": 2}
ASIDE = "読みやすさと面白さは、採点していない"


def inspect(work, card, body, styled=True):
    """1場面の稿を調べる。結果は、強い順・出る順。"""
    if work.config["form"] == "game":
        from ..script.check import inspect as script
        found, chars = script(work, card, body)
        return _report(card, found, chars, View(work, card).problems, unseen(work, card, body))
    page, view = Page(body), View(work, card)
    lexicon = Lexicon(work.words)
    voices = attribute(page, work, view.cast)
    found = [make("actor_unaware" if p["rule"] in ("actor_unaware", "use_unknown") else "beat_order", None, "", f"{p['at']}：{p['detail']}", "error")
             for p in view.problems if p["rule"] in ("actor_unaware", "use_unknown")]
    found += [*secrets.check(page, view, voices, lexicon), *world.check(page, view, voices, lexicon)]
    found += [*voice.check(work, voices, view.cast), *lore.check(work, page, voices, view, lexicon), *alibi.check(page, view, voices)]
    if styled:
        found += [*style.check(page), *style.house(page, work.rules), *habit.check(work, card, page)]
    for f in found:
        f["line"] = page.line(f["at"]) if f["at"] is not None else None
    return _report(card, found, len(body.strip()), view.problems, unseen(work, card, body, voices))


def unseen(work, card, body, voices=()):
    """この検査で見ていないこと。指摘が0件でも、ここにある物は確かめたことにならない。"""
    from ..lore.book import of as lore_of
    from ..voice.book import of as book_of
    from .claims import latest
    out, book = [], book_of(work)
    if latest(work, card, body)["status"] in ("none", "stale", "incomplete"):
        out.append("確認票（zenith verify）がまだ無い。言い換えた秘密、行動の中身、正本との意味の食い違いは、語の一致でしか見ていない")
    mute = [work.name(w) for w in card["cast"] if book is None or not book.rows(w)]
    if mute:
        out.append(f"台詞集が無い：{'・'.join(mute)}。話し方は、人物表に書いた一人称と呼び方だけを見た")
    if lore_of(work) is None and (work.config.get("derivative") or work.config.get("clocks")):
        out.append("原作の表が無い。原作の時点、呼び方、知識との食い違いは見ていない")
    vague = sum(not v.sure for v in voices)
    if vague:
        out.append(f"話者を決められない台詞が{vague}行ある。その行の話し方と知識は見ていない")
    return [*out, ASIDE]


def _report(card, found, chars, plan, blind):
    found.sort(key=lambda f: (ORDER[f["severity"]], f["at"] if f["at"] is not None else -1, f["rule"]))
    return dict(scene=card["id"], chars=chars, findings=found, plan=plan, counts={s: sum(f["severity"] == s for f in found) for s in ORDER}, unseen=blind)


def standing(work, card, body):
    """確定できるか。機械検査の誤りと、確認票の結果を合わせる。"""
    from .claims import latest
    result = inspect(work, card, body)
    errors = [f for f in result["findings"] if f["severity"] == "error"]
    sheet = latest(work, card, body)
    return dict(errors=errors + sheet["errors"], warnings=[f for f in result["findings"] if f["severity"] == "warn"],
                claims=sheet["status"], plan=result["plan"], chars=result["chars"])
