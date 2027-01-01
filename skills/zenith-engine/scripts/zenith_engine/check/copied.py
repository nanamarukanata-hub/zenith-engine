"""稿が、取材した資料の文を写していないか。取材が無ければ、何も言わない。

稿の13字の並びを集めておき、資料は13字おきに見る。25字以上の写しなら、必ずどこかで当たる。
"""
from ..base import norm, read_text
from .rules import make

GRAM, LEAST = 13, 25


def runs(body, source):
    """body と source で、LEAST 字以上続けて同じ所。→ [(body での始まり, 長さ)]。どちらも norm の済んだ形。"""
    where, out, done = {}, [], 0
    for i in range(len(body) - GRAM + 1):
        where.setdefault(body[i:i + GRAM], []).append(i)
    for j in range(0, len(source) - GRAM + 1, GRAM):
        if j < done:
            continue
        best = (0, 0, 0)
        for i in where.get(source[j:j + GRAM], ()):
            a, b = 0, GRAM
            while i - a and j - a and body[i - a - 1] == source[j - a - 1]:
                a += 1
            while i + b < len(body) and j + b < len(source) and body[i + b] == source[j + b]:
                b += 1
            best = max(best, (a + b, i - a, j + b))
        if best[0] >= LEAST:
            out.append((best[1], best[0]))
            done = best[2]
    return out


def check(work, page):
    files = sorted((work.root / "research").glob("*/sources/*.txt"))
    if not files:
        return []
    flat, at = [], []
    for i, ch in enumerate(page.body):
        for c in norm(ch):
            flat.append(c)
            at.append(i)
    flat, found = "".join(flat), {}
    for path in files:
        for start, size in runs(flat, norm(read_text(path))):
            if size > found.get(start, (0,))[0]:
                found[start] = size, f"{path.parents[1].name} の {path.stem}"
    return [make("dig_copy", at[start], page.body[at[start]:at[start + size - 1] + 1][:40], f"{size}字が続けて同じ。取材『{name}』", end=at[start + size - 1] + 1) for start, (size, name) in sorted(found.items())]
