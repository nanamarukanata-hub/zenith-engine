"""稿の台詞を、作品の台詞集と突き合わせる。台詞集が無ければ、何も言わない。"""
from ..voice.book import of
from ..voice.match import Match
from .rules import make


def check(work, voices, cast):
    """話者が確かな台詞だけを見る。正本に決まりがある項目は、そちらの検査に任せる。"""
    book, found, by = of(work), [], {}
    if book is None:
        return found
    match, title = Match(book), work.config["title"]
    for v in voices:
        if not v.sure or not book.rows(v.who):
            continue
        by.setdefault(v.who, []).append(v)
        settled = work.people[v.who]
        to = next((w for w in cast if w != v.who), None) if len(cast) == 2 else None
        for rule, word, detail in match.line(v.who, v.piece.text, to, cast):
            if rule == "voice_self" and settled.get("self") or rule == "voice_call" and settled.get("calls"):
                continue
            found.append(make(rule, v.piece.start, word, f"{work.name(v.who)}：{detail}", end=v.piece.end))
        same = match.copied(v.who, v.piece.text)
        if same and same[1]["work"] != title:
            found.append(make("voice_copy", v.piece.start, v.piece.text[:40], f"{same[0]}字が続けて同じ。{same[1]['work']} {same[1]['source']}「{same[1]['text'][:40]}」", end=v.piece.end))
    for who, said in by.items():
        near = match.whole(who, [v.piece.text for v in said], cast)
        if near:
            found.append(make("voice_other", said[0].piece.start, said[0].piece.text[:40], f"{work.name(who)}の{len(said)}行が、{work.name(near)}の話し方に近い", end=said[0].piece.end))
    return found
