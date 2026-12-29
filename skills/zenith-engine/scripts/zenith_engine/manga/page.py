"""1頁の割り付け。コマ、人物、フキダシの座標（A4、ミリ、整数）を決める。

右から左、上から下に読む。フキダシは、顔とほかのフキダシに重ねず、コマの外にも出さない。
置けない時は、段の高さを足し、それでも駄目なら別の割り方を試す。最後まで置けなければ、入りきらないコマを返す。
"""
from functools import lru_cache
from itertools import product
from math import ceil, log

from .book import FACED, SIZES

W, H, EDGE, ROW, COL = 210, 297, 10, 6, 3          # 紙、外側の余白、段の間、コマの間
WIDE, TALL, LEAN = 40, 38, 6                        # コマの最小の幅と高さ、斜めの振れ
CHAR, LINE = 4, 5.5                                 # 字送り、行送り
RATIO = {"full": .38, "waist": .62, "bust": .85, "face": .85, "hand": 1, "foot": 1, "part": 1}
SHARE = {"full": .95, "waist": .88, "bust": .82, "face": .8, "hand": .5, "foot": .5, "part": .5}
HEAD = set("、。，．）」』】！？!?…‥ーっゃゅょぁぃぅぇぉッャュョァィゥェォ・：；〜")
TAIL = set("（「『【")
KANA = set("をはがのにでともへやかねよぞぜわさてばり")


# --- 字 ---
def seam(a, b):
    """a と b の間で行を替える悪さ。None は、替えてはいけない所。"""
    if b in HEAD or a in TAIL or (a.isdigit() and b.isdigit()) or (a in "…―" and a == b):
        return None
    if a in "、。！？…　":
        return 0
    if b in "んてでただ":
        return 9
    kana = "ぁ" <= b <= "ん"
    return 1 if a in KANA and not kana else 9 if ("ァ" <= a <= "ー" and "ァ" <= b <= "ー") or a.isascii() and b.isascii() else 7 if kana or "一" <= a <= "龠" and "一" <= b <= "龠" else 4


@lru_cache(4096)
def fold(text, count):
    """count 行に分ける。→ (悪さ, 行)。長さがそろい、切れ目の良い分け方。無ければ None。"""
    size, goal = len(text), len(text) / count
    best = {(0, 0): (0, None)}
    for k in range(1, count + 1):
        for end in range(k, size + 1):
            if (k == count) != (end == size):
                continue
            cost = 0 if end == size else seam(text[end - 1], text[end])
            if cost is None:
                continue
            found = [(best[k - 1, a][0] + (end - a - goal) ** 2 * .5 + cost, a) for a in range(end) if (k - 1, a) in best]
            if found:
                best[k, end] = min(found)
    if (count, size) not in best:
        return None
    out, end = [], size
    for k in range(count, 0, -1):
        start = best[k, end][1]
        out.append(text[start:end])
        end = start
    return best[count, size][0], out[::-1]


@lru_cache(4096)
def sizes(text, how):
    """フキダシの大きさの候補。→ [(幅, 高さ, 行)]。縦長で、行の少なすぎない物から。"""
    out = []
    for count in range(1, 8):
        poor, lines = (fold(text, count) if len(text) >= count else None) or (0, None)
        if not lines or max(map(len, lines)) > 14:
            continue
        across, down = count * LINE, max(map(len, lines)) * CHAR
        if how == "sign":
            across, down = down, across
        grow, pad = (1, 5) if how in ("tell", "sign") else (1, 2) if how == "sound" else (1.4, 3) if how in ("shout", "roar") else (1.28, 3)
        w, h = ceil(across * grow + pad), ceil(down * grow + pad)
        out.append((abs(log(h / w / (1.35 if how != "sign" else .4))) * (how != "sound") + poor / 25 + (count if how == "sound" else 0), w, h, tuple(lines)))
    return [o[1:] for o in sorted(out)[:3]]


# --- コマの中 ---
def hits(a, b, gap=0):
    return a[0] < b[0] + b[2] + gap and b[0] < a[0] + a[2] + gap and a[1] < b[1] + b[3] + gap and b[1] < a[1] + a[3] + gap


def cover(a, b):
    return max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])) * max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))


def stand(actors, w, h, scale, lean):
    """人物を、下にそろえて置く。1人なら lean の位置、2人以上なら右から順に等分。"""
    out, slot = [], w / max(1, len(actors))
    for n, (_, cut) in enumerate(actors):
        tall = min(h * SHARE[cut] * scale, (slot - 1) / RATIO[cut])
        fw, fh = int(tall * RATIO[cut]), int(tall)
        if fw < 5 or fh < 6:
            return None
        mid = w * lean if len(actors) == 1 else w - slot * (n + .5)
        out.append((int(min(max(mid - fw / 2, 0), w - fw)), h - fh, fw, fh))
    return out


def pack(says, actors, spots, w, h):
    """フキダシを、読む順に置く。良い置き方を8つずつ残しながら進む。"""
    heads = [(x, y, fw, ceil(fh / (1.4 if cut == "face" else 3))) for (_, cut), (x, y, fw, fh) in zip(actors, spots) if cut in FACED]
    face = {name: (x + fw / 2, y + fh / 6) for (name, _), (x, y, fw, fh) in zip(actors, spots)}
    # 重ねずに置く物の広さの合計が、内側より広ければ、試すまでもない。
    if sum(min(bw * bh for bw, bh, _ in sizes(t, how)) for t, how, _ in says) + sum(fw * fh for _, _, fw, fh in heads) > w * h:
        return None
    beam = [(0, ())]
    for text, how, who in says:
        spot = []
        for rank, (bw, bh, _) in enumerate(sizes(text, how)):
            if bw > w or bh > h:
                continue
            for x in sorted({*range(w - bw, -1, -6), 0}):
                for y in sorted({*range(0, h - bh + 1, 6), h - bh}):
                    box = (x, y, bw, bh)
                    if any(hits(box, f) for f in heads):
                        continue
                    cost = rank * 2 + y * .35 + (w - x - bw) * .12 + sum(cover(box, s) for s in spots) * .05
                    if who in face and how != "away":
                        cost += abs(x + bw / 2 - face[who][0]) * .3 + max(0, y - face[who][1]) * .3
                    spot.append((cost, box))
        spot.sort()
        grown = []
        for cost, past in beam:
            room = 0
            for more, box in spot:
                # 前のフキダシより上で右、または丸ごと上に来ると、読む順が逆になる。
                if any(hits(box, p, 1) or not (box[0] + box[2] <= p[0] + 2 and box[1] + box[3] > p[1] + 2 or box[1] >= p[1] + p[3]) for p in past):
                    continue
                grown.append((cost + more, (*past, box)))
                room += 1
                if room == 8:
                    break
        beam = sorted(grown)[:8]
        if not beam:
            return None
    return beam[0]


@lru_cache(20000)
def inside(says, actors, things, w, h):
    """コマの内側 w×h に、人物・フキダシ・物を置く。→ (人物, フキダシ, 物)。置けなければ None。"""
    if any(not any(bw <= w and bh <= h for bw, bh, _ in sizes(t, how)) for t, how, _ in says):
        return None
    main = actors or tuple((t, "part") for t in things[:1])
    for scale in (1, .82, .66, .5):
        best = None
        for lean in (.5, .34, .66, .2, .8) if len(main) == 1 else (.5,):
            spots = stand(main, w, h, scale, lean)
            got = pack(says, main, spots, w, h) if spots is not None else None
            if got and (best is None or got[0] + abs(lean - .5) * 20 < best[0]):
                best = (got[0] + abs(lean - .5) * 20, spots, got[1])
        if best:
            _, spots, boxes = best
            left, taken = [], [*spots, *boxes]
            for name in things if actors else ():
                # 物は、空いた所に。空きが無ければ置かず、コマの説明にだけ残る。
                spot = next(((x, y, s, s) for s in (22, 15, 10) for y in range(h - s, -1, -5) for x in range(0, w - s + 1, 5) if not any(hits((x, y, s, s), t, 1) for t in taken)), None)
                if spot:
                    left.append((name, spot))
                    taken.append(spot)
            return spots, boxes, left
    return None


# --- 段 ---
def cuts(n):
    """n コマを、1〜3コマの段に分ける全部の分け方。"""
    return [()] if n == 0 else [(k, *rest) for k in (1, 2, 3) if k <= n for rest in cuts(n - k)]


def share(total, weights, least):
    """整数で分ける。どれも least を下回らない。"""
    out = [max(least, round(total * w / sum(weights))) for w in weights]
    while sum(out) != total:
        step = 1 if sum(out) < total else -1
        n = max(range(len(out)), key=lambda i: (step > 0 or out[i] > least, (weights[i] / sum(weights) * total - out[i]) * step))
        out[n] += step
    return out


class Plan:
    """1つの割り方。rows は [[コマの番号, …], …]。"""

    def __init__(self, panels, rows, shifts, before):
        self.panels, self.rows = panels, rows
        self.wide = []
        for row, shift in zip(rows, shifts):
            room = W - 2 * EDGE - COL * (len(row) - 1)
            wide = share(room, [SIZES[panels[i]["size"]] ** .7 for i in row], WIDE)
            if len(row) > 1 and wide[0] + shift >= WIDE and wide[1] - shift >= WIDE:
                wide[0], wide[1] = wide[0] + shift, wide[1] - shift
            self.wide.append(wide)
        self.total = H - 2 * EDGE - ROW * (len(rows) - 1)
        self.tall = share(self.total, [max(SIZES[panels[i]["size"]] for i in row) / len(row) ** .35 for row in rows], TALL)
        self.cost = self.weigh(before)

    def weigh(self, before):
        whole = sum(SIZES[p["size"]] for p in self.panels)
        area = sum(w * h for row, h in zip(self.wide, self.tall) for w in row)
        cost = .6 if tuple(map(len, self.rows)) == before else 0
        ends = []
        for row, wide, h in zip(self.rows, self.wide, self.tall):
            for i, w in zip(row, wide):
                cost += log(w * h / area / (SIZES[self.panels[i]["size"]] / whole)) ** 2 + max(0, h / w - 1.8) + max(0, w / h - 3.2) * .6
                cost += .5 if self.panels[i]["slant"] and len(row) == 1 else 0
                cost += .3 if self.panels[i]["size"] == "small" and len(row) == 1 else 0
                cost += max(0, h / w - 1.1) if len(self.panels[i]["who"]) > 1 else 0
            ends.append({W - EDGE - sum(wide[:n]) - COL * n for n in range(1, len(wide))})
        # 上下の段で縦の溝がそろうと、読む順に迷う。
        return cost + sum(.7 for a, b in zip(ends, ends[1:]) if any(abs(x - y) < 7 for x in a for y in b))

    def frames(self, tall):
        """コマの枠。→ [(番号, 枠, 内側)]。"""
        out, y = [], EDGE
        for r, (row, wide, h) in enumerate(zip(self.rows, self.wide, tall)):
            x = W - EDGE
            for n, (i, w) in enumerate(zip(row, wide)):
                p = self.panels[i]
                x -= w
                box = [x, y, w, h]
                tilt = lambda a: a >= 0 and a + 1 < len(row) and (self.panels[row[a]]["slant"] or self.panels[row[a + 1]]["slant"])  # noqa: E731
                right, left = tilt(n - 1), tilt(n)
                inner, frame = [x + 2, y + 2, w - 4, h - 4], dict(bleed=[])
                if right or left:
                    # 溝の上を右へ、下を左へ振る。中身は、狭いほうに合わせて置く。
                    turn = LEAN if r % 2 == 0 else -LEAN
                    a, b = (turn if left else 0), (turn if right else 0)
                    frame["points"] = [[x + w + b, y], [x + w - b, y + h], [x - a, y + h], [x + a, y]]
                    inner = [inner[0] + (LEAN if left else 0), inner[1], inner[2] - LEAN * (left + right), inner[3]]
                elif p["bleed"]:
                    sides = [s for s, on in (("right", n == 0), ("left", n == len(row) - 1), ("top", r == 0), ("bottom", r == len(self.rows) - 1)) if on]
                    box[0], box[2] = (0 if "left" in sides else x), (W if "right" in sides else x + w) - (0 if "left" in sides else x)
                    box[1], box[3] = (0 if "top" in sides else y), (H if "bottom" in sides else y + h) - (0 if "top" in sides else y)
                    frame["bleed"] = sides
                out.append((i, dict(frame, **dict(zip("xywh", box))), inner))
                x -= COL
            y += h + ROW
        return out

    def fill(self, tall):
        """中身を置く。→ ({番号: 中身}, 置けなかった番号)。"""
        done, fail = {}, []
        for i, frame, inner in self.frames(tall):
            p = self.panels[i]
            order = {}
            for s in p["says"]:
                order.setdefault(s["who"], len(order))
            actors = tuple(sorted(((w["name"], w["cut"]) for w in p["who"]), key=lambda a: order.get(a[0], 99)))
            got = inside(tuple((s["text"], s["how"], s["who"]) for s in p["says"]), actors, tuple(p["things"]), inner[2], inner[3])
            if not got:
                fail.append(i)
                continue
            spots, boxes, things = got
            move = lambda b: dict(x=b[0] + inner[0], y=b[1] + inner[1], w=b[2], h=b[3])  # noqa: E731
            people = [dict(move(b), name=n, cut=c) for (n, c), b in zip(actors, spots)] if actors else [dict(move(b), name=n) for n, b in zip(p["things"], spots)]
            lines = [next(k for bw, bh, k in sizes(s["text"], s["how"]) if (bw, bh) == b[2:]) for s, b in zip(p["says"], boxes)]
            done[i] = dict(frame, figures=people + [dict(move(b), name=n) for n, b in things], boxes=[dict(move(b), lines=list(k), **s) for s, b, k in zip(p["says"], boxes, lines)])
        return done, fail

    def settle(self):
        """理想の高さで入らない段に、ほかの段から高さを回す。"""
        done, fail = self.fill(self.tall)
        if not fail:
            return done, []
        tall = list(self.tall)
        for r, row in enumerate(self.rows):
            while set(row) & set(fail) and tall[r] < self.total:
                tall[r] = min(self.total, tall[r] + 12)
                fail = [i for i in fail if i not in row or i in self.fill([tall[r]] * len(tall))[1]]
            if set(row) & set(fail):
                return None, [i for i in fail if i in row]
        over = sum(tall) - self.total
        grown = {r for r in range(len(tall)) if tall[r] > self.tall[r]}
        while over > 0:
            r = max((r for r in range(len(tall)) if r not in grown and tall[r] > TALL), key=lambda r: tall[r], default=None)
            if r is None:
                return None, [i for r in grown for i in self.rows[r]]
            tall[r], over = tall[r] - 1, over - 1
        done, fail = self.fill(tall)
        return (done, []) if not fail else (None, fail)


def layout(panels, before=()):
    """→ ([置き終えたコマ, …], 段の分け方)。入りきらなければ ({"tight": [コマの番号]}, ())。"""
    plans = []
    for comp in cuts(len(panels)):
        rows, at = [], 0
        for k in comp:
            rows.append(list(range(at, at + k)))
            at += k
        if TALL * len(rows) + ROW * (len(rows) - 1) <= H - 2 * EDGE:
            plans += [Plan(panels, rows, shifts, before) for shifts in product(*((0,) if k == 1 else (0, 14, -14) for k in comp))]
    plans.sort(key=lambda p: p.cost)
    missed = {}
    for plan in plans[:40]:
        done, fail = plan.settle()
        if done:
            return [done[i] for i in range(len(panels))], tuple(map(len, plan.rows))
        for i in fail:
            missed[i] = missed.get(i, 0) + 1
    return {"tight": sorted(missed, key=lambda i: -missed[i])[:2]}, ()


def lay(pages):
    out, before = [], ()
    for panels in pages:
        done, before = layout(panels, before) if len(panels) <= 6 else ({"tight": []}, ())
        out.append(done)
    return out
