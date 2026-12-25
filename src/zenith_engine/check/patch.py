"""段落だけの修正。直した側に新しい誤りや、根拠のない固有名が入ったら、元の段落を残す。"""
import re

from ..base import ZenithError, norm, require
from ..lang.kana import numbers
from ..lang.text import Page
from . import inspect

NAME = re.compile(r"[ァ-ヴー]{3,}|[一-龠々]{1,4}(?=(?:さん|君|くん|ちゃん|様|氏|先生))")


def novelty(work, old, new):
    """新しい段落にだけ出る、片仮名の語・人の名・数。"""
    book = norm(" ".join([old, *(f["text"] for f in work.facts.values()), *(str(p) for p in work.people.values()),
                          *(str(s) for s in work.stock.values()), *(w["w"] for w in work.words)]))
    names = {m[0] for m in NAME.finditer(new) if norm(m[0]) not in book}
    counts = {f"{new[a:b]}" for _, _, a, b in numbers(new) if norm(new[a:b]) not in book and new[a:b] not in ("一度", "二人", "一人", "一つ")}
    return sorted(names | counts)


def keys(result):
    return {(f["rule"], f["detail"]) for f in result["findings"] if f["severity"] == "error"}


def same_place(old, new):
    """台本の行の直し。字下げと固定の ID は、書き忘れても元のものを引き継ぐ。"""
    from ..script.zs import ID
    pad = old[:len(old) - len(old.lstrip(" \t"))]
    lines = new.split("\n")
    if pad and not lines[0].startswith((" ", "\t")):
        lines = [pad + x for x in lines]
    key = ID.search(old)
    if key and not any(ID.search(x) for x in lines):
        lines[0] = f"{lines[0].rstrip()} #{key[1]}"
    return "\n".join(lines)


def replace(work, card, body, line, new, allow=()):
    """line 行目から始まる段落を new に替えてみる。よくなった時だけ、替えた本文を返す。"""
    page = Page(body)
    spans = [(a, b) for a, b in page.paras if page.line(a) == line]
    require(spans, f"{line}行目から始まる段落が無い")
    a, b = spans[0]
    new = new.strip("\n")
    require(new.strip(), "直した段落が空")
    if work.config["form"] == "game":
        new = same_place(body[a:b], new)
    after = body[:a] + new + body[b:]
    try:
        old_result, new_result = inspect(work, card, body), inspect(work, card, after)
    except ZenithError as error:
        return dict(patched=False, line=line, worse=[str(error)], unknown=[], body=body, hint="記法として読めない。元の行を残した")
    worse = sorted(keys(new_result) - keys(old_result))
    fresh = [w for w in novelty(work, body, new) if w not in allow]
    if worse or fresh:
        return dict(patched=False, line=line, worse=[f"{r}：{d}" for r, d in worse], unknown=fresh, body=body,
                    hint="元の段落を残した。正本にある語だけで直すか、提案として作者に出す")
    gone = sorted(keys(old_result) - keys(new_result))
    return dict(patched=True, line=line, fixed=[f"{r}：{d}" for r, d in gone], left=new_result["counts"], body=after)
