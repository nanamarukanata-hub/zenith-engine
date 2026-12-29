"""結果を、人にもAIにも短く読める字面にする。"""


def _short(value):
    if value is None:
        return "—"
    if value is True:
        return "はい"
    if value is False:
        return "いいえ"
    if isinstance(value, (list, tuple)):
        return "、".join(_short(v) for v in value) if value else "なし"
    if isinstance(value, dict):
        return "　".join(f"{k}={_short(v)}" for k, v in value.items()) if value else "なし"
    return " ".join(str(value).split("\n"))


def pretty(value, depth=0):
    pad = "  " * depth
    if not isinstance(value, dict):
        return pad + _short(value)
    out = []
    for key, inner in value.items():
        if isinstance(inner, (list, tuple)) and inner and isinstance(inner[0], dict):
            out.append(f"{pad}{key}：")
            out += [f"{pad}  - {_short(row)}" for row in inner]
        elif isinstance(inner, dict) and any(isinstance(v, (dict, list)) and v for v in inner.values()):
            out += [f"{pad}{key}：", pretty(inner, depth + 1)]
        elif isinstance(inner, str) and "\n" in inner:
            out += [f"{pad}{key}：", *(pad + "  " + line for line in inner.split("\n"))]
        else:
            out.append(f"{pad}{key}：{_short(inner)}")
    return "\n".join(out)
