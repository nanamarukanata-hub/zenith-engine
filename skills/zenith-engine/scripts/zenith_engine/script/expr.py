"""台本の条件式。{見せた印} {trust >= 2} {a, !b | c} を読み、評価し、書き出し先の書き方へ変える。"""
import re

from ..base import ZenithError

NAME = r"[A-Za-z_][A-Za-z0-9_]*"
TOKEN = re.compile(rf"\s*(?:(-?\d+)(?!\w)|\$?({NAME})|(&&|\|\||>=|<=|===|!==|==|!=|[<>!&|(),、]))")
WORDS = {"and": "&", "&&": "&", ",": "&", "、": "&", "or": "|", "||": "|", "not": "!", "is": "==", "isnot": "!=", "===": "==", "!==": "!=", "eq": "==", "neq": "!=", "gt": ">", "gte": ">=",
         "lt": "<", "lte": "<=", "True": "true", "False": "false"}
OPS = {"==": lambda a, b: a == b, "!=": lambda a, b: a != b, ">": lambda a, b: a > b, "<": lambda a, b: a < b,
       ">=": lambda a, b: a >= b, "<=": lambda a, b: a <= b}
STYLE = {"zs": ("{a}, {b}", "{a} | {b}", "!{a}"), "ink": ("{a} and {b}", "{a} or {b}", "not {a}"), "yarn": ("{a} and {b}", "{a} or {b}", "not {a}"),
         "js": ("{a} && {b}", "{a} || {b}", "!{a}")}


def parse(raw):
    """["var", 名] ["cmp", 名, 演算, 数] ["not", x] ["and", a, b] ["or", a, b] の入れ子。"""
    tokens, at = [], 0
    raw = raw.strip()
    while at < len(raw):
        m = TOKEN.match(raw, at)
        if not m:
            raise ZenithError(f"条件 {{{raw}}} が読めない。印は英数字と _、組み合わせは , | ! ( )")
        tokens.append(("num", int(m[1])) if m[1] else ("op", WORDS.get(m[2] or m[3], m[2] or m[3])) if m[3] or m[2] in WORDS else ("name", m[2]))
        at = m.end()
        while at < len(raw) and raw[at].isspace():
            at += 1

    def bad():
        return ZenithError(f"条件 {{{raw}}} が読めない")

    def peek():
        return tokens[0] if tokens else (None, None)

    def either(sign, inner):
        left = inner()
        while peek() == ("op", sign):
            tokens.pop(0)
            left = ["or" if sign == "|" else "and", left, inner()]
        return left

    def single():
        if not tokens:
            raise bad()
        kind, value = tokens.pop(0)
        if (kind, value) == ("op", "!"):
            return negate(single())
        if (kind, value) == ("op", "("):
            inner = whole()
            if not tokens or tokens.pop(0) != ("op", ")"):
                raise bad()
            return inner
        if kind != "name":
            raise bad()
        if value in ("true", "false"):
            return ["const", value == "true"]
        if peek()[0] == "op" and peek()[1] in OPS:
            sign = tokens.pop(0)[1]
            kind, right = tokens.pop(0) if tokens else (None, None)
            if kind == "num":
                return ["cmp", value, sign, right]
            if kind == "name" and right in ("true", "false") and sign in ("==", "!="):
                return ["var", value] if (right == "true") == (sign == "==") else ["not", ["var", value]]
            raise ZenithError(f"条件 {{{raw}}}：比べられるのは数と true・false だけ")
        return ["var", value]

    def whole():
        return either("|", lambda: either("&", single))

    out = whole()
    if tokens:
        raise bad()
    return out


def negate(e):
    return e[1] if e[0] == "not" else ["not", e]


def both(a, b):
    return ["and", a, b] if a and b else a or b


def names(e):
    if e is None or e[0] == "const":
        return set()
    return {e[1]} if e[0] in ("var", "cmp") else set().union(*(names(x) for x in e[1:]))


def bounds(e):
    """比べている数。名 → {数}"""
    if e is None or e[0] in ("const", "var"):
        return []
    return [(e[1], e[3])] if e[0] == "cmp" else [x for inner in e[1:] for x in bounds(inner)]


def holds(e, env):
    if e is None:
        return True
    kind = e[0]
    if kind == "const":
        return e[1]
    if kind == "var":
        return bool(env.get(e[1], False))
    if kind == "cmp":
        return OPS[e[2]](int(env.get(e[1], 0)), e[3])
    if kind == "not":
        return not holds(e[1], env)
    return holds(e[1], env) and holds(e[2], env) if kind == "and" else holds(e[1], env) or holds(e[2], env)


def text(e, style="zs", name=lambda n: n):
    """書き出し先の書き方。or を含む部分だけを括弧で囲む。"""
    mark = {"yarn": "$"}.get(style, "")
    kind = e[0]
    if kind == "const":
        return "true" if e[1] else "false"
    if kind == "var":
        return mark + name(e[1])
    if kind == "cmp":
        return f"{mark}{name(e[1])} {e[2]} {e[3]}"
    form = STYLE[style]
    inner = [text(x, style, name) for x in e[1:]]
    if kind == "not":
        return form[2].format(a=inner[0] if e[1][0] == "var" else f"({inner[0]})")
    if style == "yarn":
        # not の効く範囲が処理系で違うので、括弧で決めておく。
        inner = [f"({t})" if x[0] == "not" else t for x, t in zip(e[1:], inner)]
    if kind == "and":
        inner = [f"({t})" if x[0] == "or" else t for x, t in zip(e[1:], inner)]
    return form[0 if kind == "and" else 1].format(a=inner[0], b=inner[1])
