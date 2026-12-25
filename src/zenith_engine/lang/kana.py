"""かな・数・色・時刻など、表記が違っても同じものを、同じ値にする。"""
import re

KATA = {i: i - 0x60 for i in range(0x30A1, 0x30F7)}
DIGIT = {c: i for i, c in enumerate("〇一二三四五六七八九")} | {"零": 0, "両": 2}
UNIT = {"十": 10, "百": 100, "千": 1000}
COUNTERS = ("時間|分間|分|秒|時|日間|日|週間|か月|ヶ月|カ月|年|月|歳|才|人|本|個|枚|冊|通|発|台|隻|匹|頭|羽|回|度|階|段|間|杯|足|着|"
            "センチ|メートル|キロ|ミリ|グラム|トン|円|パーセント|％|丁|号|番|つ")
NUMBER = re.compile(rf"([0-9０-９〇零一二三四五六七八九十百千万]+)({COUNTERS})(半)?")
COLORS = {"赤": "赤 紅 朱 緋 真紅 深紅 レッド", "青": "青 蒼 碧 藍 紺 ブルー 水色 空色 瑠璃", "黒": "黒 漆黒 墨 ブラック 烏", "白": "白 純白 雪 ホワイト 白銀",
          "茶": "茶 褐 栗 鳶 焦茶 ブラウン 琥珀 飴", "金": "金 黄金 ブロンド 蜂蜜", "銀": "銀 シルバー 灰銀", "灰": "灰 鼠 グレー 鉛",
          "緑": "緑 翠 翡翠 グリーン 萌黄", "紫": "紫 菫 藤色 バイオレット", "黄": "黄 山吹 イエロー", "桃": "桃 ピンク 桜色 薔薇", "橙": "橙 オレンジ 柿色"}
COLOR = {w: k for k, v in COLORS.items() for w in v.split()}
COLOR_WORD = "(" + "|".join(sorted(COLOR, key=len, reverse=True)) + ")"


def hira(value):
    return value.translate(KATA)


def number(value):
    """漢数字と算用数字を整数にする。読めなければ None。"""
    value = value.translate({0xFF10 + i: str(i) for i in range(10)})
    if value.isdigit():
        return int(value)
    if all(c in DIGIT or c.isdigit() for c in value):
        return int("".join(str(DIGIT.get(c, c)) for c in value))
    total = 0
    for part in value.split("万") if "万" in value else [value]:
        section, digit = 0, None
        for c in part:
            if c in UNIT:
                section += (1 if digit is None else digit) * UNIT[c]
                digit = None
            elif c in DIGIT or c.isdigit():
                digit = DIGIT.get(c, None) if c in DIGIT else int(c)
            else:
                return None
        total = total * 10000 + section + (digit or 0)
    return total


def numbers(text):
    """(数, 単位, 開始, 終了)。一時間半は 1.5 時間、半は .5 を足す。"""
    out = []
    for m in NUMBER.finditer(text):
        n = number(m[1])
        if n is not None:
            out.append((n + (0.5 if m[3] else 0), m[2], m.start(), m.end()))
    return out


def quantity(text):
    found = numbers(text)
    return found[0][:2] if len(found) == 1 else None


def color(text):
    m = re.search(COLOR_WORD, text)
    return COLOR[m[1]] if m else None
