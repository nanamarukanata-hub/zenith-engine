"""本文を、地の文・台詞・心の声と、文へ分ける。位置は元の本文の文字番号。"""
from bisect import bisect_right
from dataclasses import dataclass
import re

OPEN, CLOSE = {"「": "」", "『": "』", "（": "）"}, {"」", "』", "）"}
END = "。！？!?"
MARKS, STOPS = re.compile("[「」『』（）]"), re.compile("[「」『』（）。！？!?]")


@dataclass(frozen=True)
class Piece:
    kind: str       # say 台詞／tell 地の文／think 心の声・括弧書き
    start: int
    end: int
    text: str
    para: int
    line: int


class Page:
    def __init__(self, body):
        self.body = body
        self.breaks = [m.start() for m in re.finditer("\n", body)]
        self.paras, self.pieces, self.unclosed = [], [], []
        start = 0
        for end in [*self.breaks, len(body)]:
            if body[start:end].strip():
                self.paras.append((start, end))
            start = end + 1
        self._cut()
        self.sentences = [s for p in self.pieces for s in self._sentences(p)]

    def line(self, at):
        return bisect_right(self.breaks, at - 1) + 1 if at else 1

    def _add(self, kind, start, end, para):
        raw = self.body[start:end]
        lead = len(raw) - len(raw.lstrip())
        if raw.strip():
            self.pieces.append(Piece(kind, start + lead, start + len(raw.rstrip()), raw.strip(), para, self.line(start + lead)))

    def _cut(self):
        body, carry = self.body, None
        for n, (start, end) in enumerate(self.paras):
            # 台詞が段落をまたぐ書き方があるので、閉じていない鉤括弧は次の段落へ引き継ぐ。
            stack, mark = ([carry] if carry else []), start
            for m in MARKS.finditer(body, start, end):
                i, ch = m.start(), m[0]
                if ch in OPEN:
                    if not stack:
                        self._add("tell", mark, i, n)
                        mark = i + 1
                    stack.append((ch, i))
                elif ch in CLOSE and stack:
                    if OPEN[stack[-1][0]] == ch:
                        top = stack.pop()
                        if not stack:
                            self._add("think" if top[0] == "（" else "say", mark, i, n)
                            mark = i + 1
            carry = stack[0] if stack and body[end:end + 2].strip("\n　 ")[:1] != "「" and stack[0][0] == "「" and "」" in body[end:end + 400] else None
            if stack and not carry:
                self.unclosed.append(stack[0][1])
            if stack:
                self._add("think" if stack[0][0] == "（" else "say", mark, end, n)
            else:
                self._add("tell", mark, end, n)

    def _sentences(self, piece):
        depth, begin, text = 0, 0, piece.text
        for m in STOPS.finditer(text):
            i, ch = m.start(), m[0]
            if ch in OPEN:
                depth += 1
            elif ch in CLOSE:
                depth = max(0, depth - 1)
            elif ch in END and not depth and (i + 1 == len(text) or text[i + 1] not in END + "」』）"):
                yield self._piece(piece, begin, i + 1)
                begin = i + 1
        if text[begin:].strip():
            yield self._piece(piece, begin, len(text))

    def _piece(self, piece, a, b):
        raw = piece.text[a:b]
        lead = len(raw) - len(raw.lstrip())
        at = piece.start + a + lead
        return Piece(piece.kind, at, piece.start + b, raw.strip(), piece.para, self.line(at))

    def of(self, kind):
        return [p for p in self.pieces if p.kind == kind]

    def told(self):
        return [s for s in self.sentences if s.kind == "tell"]

    def at(self, pos):
        """その位置を含む文。"""
        i = bisect_right([s.start for s in self.sentences], pos) - 1
        return self.sentences[i] if i >= 0 and pos < self.sentences[i].end else None

    def chars(self):
        return sum(1 for ch in self.body if not ch.isspace())


def bare(text):
    """入れ子の引用を抜いた台詞。引用された別人の言葉を、話者の口調と取り違えない。"""
    while True:
        cut = re.sub(r"『[^『』]*』|「[^「」]*」", "", text)
        if cut == text:
            return text
        text = cut


def quote(text, at, width=28):
    """指摘に付ける、前後つきの短い引用。"""
    a, b = max(0, at - width // 2), min(len(text), at + width)
    return ("…" if a else "") + " ".join(text[a:b].split()) + ("…" if b < len(text) else "")
