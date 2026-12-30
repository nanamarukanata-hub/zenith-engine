"""伏せた事実が、表記・読み・切れ目・言い換えのどれかで本文に出ていないか。"""
from ..lang.lexicon import Lexicon
from ..lang.speakers import attribute
from ..lang.text import quote
from ..lang.trace import COMMON, WORD, Flat, plain, traces  # noqa: F401
from .rules import make


def units(work, fact, lexicon):
    """事実の中身を、言い換えの群の並びにする。"""
    secret, out, seen = fact["secret"], [], set()
    for who in work.people:
        if any(n in fact["text"] for n in work.names(who)):
            out.append(("who", set(work.names(who))))
            seen.update(n for n in work.names(who))
    rest = fact["text"]
    for n in sorted(seen, key=len, reverse=True):
        rest = rest.replace(n, "／")
    for word in [*(m[0] for m in WORD.finditer(rest)), *secret.get("words", [])]:
        inside = [p for p, *_ in lexicon.find(word) if p not in COMMON]
        for part in inside or [word]:
            keys = lexicon.key(part) | {word}
            if part not in COMMON and (len(part) > 1 or part in lexicon.same) and not any(keys & k for _, k in out):
                out.append(("what", keys))
    return out


def meaning(page, work, fact, lexicon, card=None, seen=None):
    """1文か、前の文と合わせた範囲に、事実の部品がそろって出ているか。カードが書けと言った動作の部品は、漏れに数えない。"""
    asked = [(b["mark"], b["do"]) for b in (card or {}).get("beats", []) if b.get("mark")]
    asked += [(card["stop_mark"], card["stop"])] if card and card.get("stop_mark") else []
    every = units(work, fact, lexicon)
    if len(every) < 3:
        return None
    best, seen = None, {} if seen is None else seen
    for i, s in enumerate(page.sentences):
        near = page.sentences[i - 1].text if i and s.para - page.sentences[i - 1].para <= 1 else ""
        if i not in seen:
            seen[i] = lexicon.words(s.text) | {m[0] for m in WORD.finditer(s.text)}
        found = seen[i]
        told = "".join(line for mark, line in asked if mark in s.text)
        parts = [(kind, keys) for kind, keys in every if not any(k in told for k in keys)]
        hit = sum(any(k in s.text if kind == "who" or len(k) > 1 else k in found for k in keys) for kind, keys in parts)
        if hit < 2:
            continue
        both = sum(any(k in s.text + near for k in keys if len(k) > 1 or kind == "who") or bool(keys & found) for kind, keys in parts)
        what = sum(bool(keys & found) or any(len(k) > 1 and k in s.text for k in keys) for kind, keys in parts if kind == "what")
        if both >= 3 and what >= 2 and both / len(every) >= 0.6 and (best is None or both > best[1]):
            best = (s, both)
    return best and dict(sentence=best[0], hit=best[1], of=len(every))


def check(page, view, voices=None, lexicon=None):
    work, found = view.work, []
    lexicon = lexicon or Lexicon(work.words)
    voices = attribute(page, work, view.cast) if voices is None else voices
    flat, seen = Flat(page.body), {}        # seen は、文ごとに拾った語。事実ごとに拾い直さない
    speaker = lambda at: next((v for v in voices if v.piece.start <= at < v.piece.end), None)  # noqa: E731
    for key, mode in view.secrets.items():
        fact = work.facts[key]
        hits = traces(flat, fact["secret"])
        if mode in ("hidden", "held", "reader_only"):
            for rule, a, b, word in hits:
                found.append(make(rule, a, quote(page.body, a), f"{key}：{word}", "warn" if mode == "reader_only" else None, b, fact=key))
            if not hits:
                near = meaning(page, work, fact, lexicon, view.card, seen)
                if near:
                    s = near["sentence"]
                    found.append(make("secret_meaning", s.start, s.text[:60], f"{key}：部品 {near['hit']}/{near['of']}", end=s.end, fact=key))
        for _, a, b, _ in hits:
            v = speaker(a)
            if v and v.sure and not view.aware(v.who, key):
                found.append(make("speaker_unaware", a, quote(page.body, a), f"{work.name(v.who)}は {key} を知らない", end=b, fact=key))
    return found
