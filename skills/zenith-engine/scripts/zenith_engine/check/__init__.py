"""稿の検査。機械で分かることと、確かめる役の照合を合わせて、確定してよいかを決める。"""
from ..lang.lexicon import Lexicon
from ..lang.speakers import attribute
from ..lang.text import Page
from ..store.view import View
from . import habit, lore, secrets, style, voice, world
from .rules import RULES, make  # noqa: F401

ORDER = {"error": 0, "warn": 1, "note": 2}


def inspect(work, card, body, styled=True):
    """1場面の稿を調べる。結果は、強い順・出る順。"""
    if work.config["form"] == "game":
        from ..script.check import inspect as script
        found, chars = script(work, card, body)
        return _report(card, found, chars, View(work, card).problems)
    page, view = Page(body), View(work, card)
    lexicon = Lexicon(work.words)
    voices = attribute(page, work, view.cast)
    found = [make("actor_unaware" if p["rule"] in ("actor_unaware", "use_unknown") else "beat_order", None, "", f"{p['at']}：{p['detail']}", "error")
             for p in view.problems if p["rule"] in ("actor_unaware", "use_unknown")]
    found += [*secrets.check(page, view, voices, lexicon), *world.check(page, view, voices, lexicon)]
    found += [*voice.check(work, voices, view.cast), *lore.check(work, page, voices, view, lexicon)]
    if styled:
        found += [*style.check(page), *style.house(page, work.rules), *habit.check(work, card, page)]
    for f in found:
        f["line"] = page.line(f["at"]) if f["at"] is not None else None
    return _report(card, found, len(body.strip()), view.problems)


def _report(card, found, chars, plan):
    found.sort(key=lambda f: (ORDER[f["severity"]], f["at"] if f["at"] is not None else -1, f["rule"]))
    return dict(scene=card["id"], chars=chars, findings=found, plan=plan, counts={s: sum(f["severity"] == s for f in found) for s in ORDER})


def standing(work, card, body):
    """確定できるか。機械検査の誤りと、確認票の結果を合わせる。"""
    from .claims import latest
    result = inspect(work, card, body)
    errors = [f for f in result["findings"] if f["severity"] == "error"]
    sheet = latest(work, card, body)
    return dict(errors=errors + sheet["errors"], warnings=[f for f in result["findings"] if f["severity"] == "warn"],
                claims=sheet["status"], plan=result["plan"], chars=result["chars"])
