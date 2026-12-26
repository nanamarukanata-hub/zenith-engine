"""構成の計画の、わざと壊した例と正しい例を作る。検査を書く前に作った。

    python3 evals/arc/make.py      cases.json を書き出す
作品 a は決まりを固めるため、作品 b は固めた後に確かめるため。want は、鳴るべき物の全部（規則:相手）。
位置のずれと順番の逆は、原因が1つなら1回だけ知らせる（位置で鳴れば、順番では鳴らさない）。
"""
import copy
import json
from pathlib import Path

CASES = []


def plan(rows, kind="book", **more):
    return dict(kind=kind, rows=[{k: v for k, v in zip(("at", "chars", "force", "what", "point"), r, strict=False) if v is not None} for r in rows], **more)


# 10章・9万5千字
TEN = plan([(1, 9000, 3, "夜勤の測候所で、灯里が計器の嘘を見抜く"), (2, 9500, 2, "読めない一夜を埋めないと、測候所が閉まる", "tie"), (3, 9500, 3, "記録を持ち出し、所長に背く", "commit"),
            (4, 9000, 2, "二人で峠の小屋を調べる"), (5, 10000, 4, "消された一夜は、灯里を守るために消されていた", "shift"), (6, 10000, 3, "聞き込みの相手が、口を閉ざす"),
            (7, 10000, 4, "町が、二人を締め出す"), (8, 9000, 4, "数字だけを信じた灯里の報告で、久世が捕まる", "wound"), (9, 11000, 5, "灯里は、数字の無い証言で町を動かす", "settle"),
            (10, 8000, 2, "測候所は残り、灯里の席は無い", "after")])
# 6章18場面・12万字
SIX = plan([([1, 1], 6000, 2, "荷を運ぶ船で、澪が名を偽る"), ([1, 2], 7000, 3, "船長が、澪の弟の指輪をしている"), ([1, 3], 7000, 3, "弟を返す代わりに、海図を盗めと言われる", "tie"),
            ([2, 1], 6500, 2, "断る口実を探す"), ([2, 2], 7000, 4, "船長室の錠を開け、船を降りられなくなる", "commit"), ([2, 3], 6500, 2, "見張りの少年に、字を教える"),
            ([3, 1], 6500, 3, "嘘の海図で、一度うまくいく"), ([3, 2], 6500, 2, "鯨の歌"), ([3, 3], 7500, 4, "弟は、自分の意思で船に残っていた", "shift"),
            ([4, 1], 6000, 2, "弟と口をきかない"), ([4, 2], 7000, 3, "嵐の前の修理"), ([4, 3], 6500, 4, "追手の灯"),
            ([5, 1], 6500, 3, "弟を連れ戻すと決める"), ([5, 2], 7000, 5, "澪の嘘のせいで、少年が海へ落ちる", "wound"), ([5, 3], 5500, 2, "空の寝台"),
            ([6, 1], 7000, 4, "本当の名を明かして、舵を握る"), ([6, 2], 7500, 6, "海図を捨て、弟の読む星で港に着く", "settle"), ([6, 3], 5500, 1, "弟の船を見送る。指輪は手元に無い", "after")])
# 12章・11万字
TWELVE = plan([(1, 8000, 2, "古書店で、朔が値札を書きかえる"), (2, 9000, 3, "祖父の借金の証文を、同業の柚木が持って来る", "tie"), (3, 9500, 2, "証文を破らず、市に店を出すと言う"),
               (4, 9000, 4, "祖父の蔵書を、全部売りに出す", "commit"), (5, 9500, 3, "市の一日目、よく売れる"), (6, 9500, 2, "柚木と、値付けの勝負"),
               (7, 9500, 5, "証文は、祖父が柚木の父を助けるために書いた物だった", "shift"), (8, 9000, 3, "売った本を、買い戻しに回る"), (9, 9500, 4, "朔が値札で隠したことが、柚木の店を潰す", "wound"),
               (10, 9000, 3, "空の棚"), (11, 10500, 6, "値を付けずに、一冊を読んで聞かせる", "settle"), (12, 8000, 2, "店は半分になり、棚に柚木の本が並ぶ", "after")])
# 長い7章・10万5千字
SEVEN = plan([(1, 14000, 3, "消防署の台所で、環が夜食を作る。火の夢を見る", "tie"), (2, 15000, 4, "異動を断り、旧市街の班に入る", "commit"), (3, 15000, 3, "出動のたびに、同じ匂い"),
              (4, 16000, 5, "火をつけていたのは、助けた子の親だった", "shift"), (5, 15000, 4, "黙っていた環のせいで、班長が火傷を負う", "wound"),
              (6, 17000, 6, "名を呼んで、親を火の外へ出す", "settle"), (7, 13000, 2, "班長のいない台所で、夜食を作る", "after")])


def case(world, base, why, want=(), **edits):
    """edits：rows={行番号: {鍵: 値（None で消す）}}、drop=[行番号]、add=[(位置, 行)]、top={鍵: 値}"""
    doc = copy.deepcopy(base)
    for i, change in edits.get("rows", {}).items():
        for k, v in change.items():
            doc["rows"][i - 1].pop(k, None) if v is None else doc["rows"][i - 1].__setitem__(k, v)
    for i in sorted(edits.get("drop", []), reverse=True):
        doc["rows"].pop(i - 1)
    doc.update(edits.get("top", {}))
    n = sum(c["world"] == world and bool(c["want"]) == bool(want) for c in CASES) + 1
    CASES.append(dict(id=f"{world}-{'x' if want else 'o'}{n:02}", world=world, form=edits.get("form", "novel"), why=why, want=list(want), plan=doc))


def move(a, b, base):
    """節目を、a 行から b 行へ移す。"""
    return {a: {"point": None}, b: {"point": base["rows"][a - 1]["point"]}}


def flat(value, *rows):
    return {i: {"force": value} for i in rows}


# ---- 作品 a：壊した計画
case("a", TEN, "断れない事情が無い", ["arc_missing:tie"], rows={2: {"point": None, "what": "所長と、昼飯を食べる"}})
case("a", TEN, "自分で選ぶ所が無い", ["arc_missing:commit"], rows={3: {"point": None, "what": "流されて、記録を見る"}})
case("a", SIX, "中盤で、目的の意味が変わらない", ["arc_missing:shift"], rows={9: {"point": None, "what": "敵の船が増える"}})
case("a", TEN, "主人公の誤りが、誰も傷つけない", ["arc_missing:wound"], rows={8: {"point": None, "what": "嵐で小屋が壊れる"}})
case("a", SIX, "決着が書いていない", ["arc_missing:settle"], rows={17: {"point": None, "what": "援軍が来る"}})
case("a", TEN, "代償の見える日常が無く、決着で終わる", ["arc_missing:after"], drop=[10])
case("a", TEN, "断れない事情が、全体の3割まで来ない", ["arc_place:tie"], rows=move(2, 4, TEN) | {3: {"point": None}, 5: {"point": ["commit", "shift"], "why": None}}, top={"skip": {"commit": "戻れなくなる選択と、意味の変わる事実を同じ場面に重ねる"}})
case("a", TEN, "戻れなくなるのが、半分を過ぎてから", ["arc_place:commit"], rows=move(3, 6, TEN))
case("a", TEN, "目的の意味が、2割で変わる", ["arc_place:shift"], rows={5: {"point": None}, 2: {"point": ["shift", "tie"]}})
case("a", SIX, "目的の意味が変わるのが、7割過ぎ", ["arc_place:shift"], rows=move(9, 13, SIX))
case("a", SIX, "誤りが傷つけるのが、4割の所", ["arc_place:wound"], rows=move(14, 8, SIX))
case("a", SIX, "決着が、6割で付いてしまう", ["arc_place:settle"], rows=move(17, 11, SIX))
case("a", TEN, "決着の後の日常が、7割から始まる", ["arc_place:after"], rows=move(10, 7, TEN))
case("a", TEN, "序盤の字数がふくらみ、事情も選択も遅れる", ["arc_place:tie", "arc_place:commit"], rows={1: {"chars": 22000}, 2: {"chars": 24000}})
case("a", TEN, "終盤の字数が足りず、傷も決着も最後に押し込まれる", ["arc_place:wound", "arc_place:settle"], rows={9: {"chars": 1200}, 10: {"chars": 900}})
case("a", TEN, "一番強い所が、2章にある", ["arc_peak:peak"], rows=flat(6, 2))
case("a", TEN, "決着が、中盤の山より低い", ["arc_peak:peak"], rows={5: {"force": 5}, 9: {"force": 3}})
case("a", SIX, "前半の山と、同じ高さまでしか行かない", ["arc_peak:peak"], rows={5: {"force": 6}})
case("a", TEN, "決着より、前の追い出しのほうが強い", ["arc_peak:peak"], rows={7: {"force": 6}})
case("a", TEN, "強さ4が、4章続く", ["arc_flat:5"], rows=flat(4, 6))
case("a", SIX, "中盤の3場面が、どれも2", ["arc_flat:10"], rows=flat(2, 11, 12))
case("a", SIX, "静かな所が、4場面続く", ["arc_flat:6"], rows=flat(2, 7, 9), top={"skip": {}})
case("a", TEN, "理由は書いたが、別の節目の理由だった", ["arc_missing:wound"], rows={8: {"point": None}}, top={"skip": {"shift": "目的の意味は、最後まで変えない"}})
case("a", TEN, "節目が1つも書いていない", [f"arc_missing:{p}" for p in ("tie", "commit", "shift", "wound", "settle", "after")], rows={i: {"point": None} for i in range(1, 11)})
case("a", SIX, "選択の後で、断れない事情が来る", ["arc_order:commit"], rows={3: {"point": "commit", "chars": 3000}, 5: {"point": None}, 4: {"point": "tie", "chars": 2000}})

# ---- 作品 a：正しい計画
case("a", TEN, "10章")
case("a", SIX, "18場面")
case("a", TEN, "戻れなくなった所から始める。理由あり", rows={3: {"point": None}, 1: {"point": "commit", "why": "もう記録を持ち出した後の、逃げる列車から始める"}})
case("a", TEN, "中盤で意味を変えない。理由あり", rows={5: {"point": None}}, top={"skip": {"shift": "追う物が最後まで同じであることが、この話の怖さになる"}})
case("a", TEN, "決着で切る。日常は描かない。理由あり", drop=[10], top={"skip": {"after": "代償は決着の場面の最後の1行で見せ、暮らしは読者に渡す"}})
case("a", SIX, "静かな5場面を、わざと続ける。理由あり", rows=flat(2, 7, 8, 9, 10) | {7: {"force": 2, "why": "嵐の前の凪を、長さで感じさせる"}})
case("a", TEN, "山を下げていく。理由あり", rows={5: {"force": 6}}, top={"skip": {"peak": "一番大きな音は中盤で鳴り、後は静かになるほど怖い"}})
case("a", TEN, "事情と選択が、同じ章にある", rows={2: {"point": ["tie", "commit"]}, 3: {"point": None}})
case("a", TEN, "強さを付けていない", rows={i: {"force": None} for i in range(1, 11)})
case("a", TEN, "字数を決めていない", rows={i: {"chars": None} for i in range(1, 11)})
case("a", TEN, "同じ強さが2つ並ぶ", rows={6: {"force": 3}, 7: {"force": 3}, 3: {"force": 2}, 4: {"force": 3}})
case("a", TEN, "全体に静かだが、少しずつ上がる", rows={i: {"force": f} for i, f in enumerate((1, 1, 2, 1, 2, 1, 2, 2, 3, 1), 1)})
case("a", SIX, "偽の答えと本当の答えで、意味が2度変わる", rows={6: {"point": "shift"}})
case("a", SIX, "山の高さが、7割の傷と決着で並ぶ", rows={14: {"force": 6}})
case("a", plan([(1, 26000, 2, "町に来る", ["tie", "commit"]), (2, 25000, 3, "町の嘘を知る", "shift"), (3, 26000, 4, "友を失う", "wound"), (4, 25000, 5, "町を出る", ["settle", "after"])]), "4部だけの粗い計画")
case("a", plan([(1, 3000, 2, "傘を返しに行く"), (2, 3000, 2, "傘の話をする"), (3, 2000, 3, "返すのは傘ではなかった")], "short"), "短編")
case("a", plan([([4, 1], 1500, 3, "前の件を皮肉られる"), ([4, 2], 2000, 4, "帳簿の嘘を当てる"), ([4, 3], 1000, 2, "次の客")], "episode"), "連載の1話")
case("a", plan([(1, 800, 4, "駅で足止め"), (2, 900, 2, "選択肢"), (3, 700, 1, "見送る")], "game"), "台本", form="game")
case("a", plan([(1, None, 2, "橋が落ちる"), (2, None, 3, "書斎を調べる"), (3, None, 1, "朝")], "table"), "卓上ゲーム", form="game")

# ---- 作品 b：確かめる用
case("b", TWELVE, "断れない事情が無い", ["arc_missing:tie"], rows={2: {"point": None, "what": "常連が、本を値切る"}})
case("b", SEVEN, "自分で選ぶ所が無い", ["arc_missing:commit"], rows={2: {"point": None, "what": "命令で、旧市街に移る"}})
case("b", SEVEN, "意味の変わる事実が無い", ["arc_missing:shift"], rows={4: {"point": None, "what": "火が大きくなる"}})
case("b", TWELVE, "誤りの代金を、払っていない", ["arc_missing:wound"], rows={9: {"point": None, "what": "雨で客が来ない"}})
case("b", TWELVE, "決着が無い", ["arc_missing:settle"], rows={11: {"point": None, "what": "市が終わる"}})
case("b", SEVEN, "その後が無い", ["arc_missing:after"], drop=[7])
case("b", TWELVE, "事情が、5章まで来ない", ["arc_place:tie"], rows=move(2, 5, TWELVE))
case("b", TWELVE, "戻れなくなるのが、6章", ["arc_place:commit"], rows=move(4, 6, TWELVE))
case("b", TWELVE, "意味が変わるのが、3章", ["arc_place:shift"], rows=move(7, 3, TWELVE))
case("b", SEVEN, "意味が変わるのが、長い章で1つ遅い", ["arc_place:shift"], rows={4: {"point": None}, 5: {"point": ["shift", "wound"]}})
case("b", TWELVE, "誤りが傷つけるのが、6章", ["arc_place:wound"], rows=move(9, 6, TWELVE))
case("b", TWELVE, "決着が8章で付き、4章ぶん余る", ["arc_place:settle"], rows=move(11, 8, TWELVE))
case("b", TWELVE, "中盤の章が倍になり、傷が9割へずれる", ["arc_place:wound"], rows={5: {"chars": 26000}, 8: {"chars": 26000}, 10: {"chars": 2000}, 11: {"chars": 5000}, 12: {"chars": 3000}, 7: {"point": None}, 6: {"chars": 28000, "point": "shift"}})
case("b", SEVEN, "選んだ後で、断れない事情が来る", ["arc_order:commit"], rows={1: {"point": "commit"}, 2: {"point": "tie"}})
case("b", SEVEN, "一番強いのが、1章の夢", ["arc_peak:peak"], rows=flat(7, 1))
case("b", TWELVE, "4章の売り立てと、決着が同じ強さ", ["arc_peak:peak"], rows={4: {"force": 6}})
case("b", TWELVE, "決着が、中盤の発見より弱い", ["arc_peak:peak"], rows={11: {"force": 4}})
case("b", TWELVE, "強さ3が、3章続く", ["arc_flat:5"], rows=flat(3, 6, 7) | {7: {"force": 3}})
case("b", TWELVE, "終わりの前に、同じ強さが3つ", ["arc_flat:8"], rows=flat(3, 9))
case("b", TWELVE, "山の理由は書いたが、節目が抜けている", ["arc_missing:settle"], rows={11: {"point": None}}, top={"skip": {"peak": "静かに終える"}})

case("b", TWELVE, "12章")
case("b", SEVEN, "長い7章")
case("b", SEVEN, "事情を描かずに始める。理由あり", rows={1: {"point": None}}, top={"skip": {"tie": "環は初めから断る気が無い。断れないのは周りのほうで、それを2章で見せる"}})
case("b", TWELVE, "決着を早め、長い余韻を取る。理由あり", rows={11: {"point": None, "force": 3}, 8: {"point": "settle", "force": 6, "why": "勝った後の暮らしを読ませる話なので、勝負は先に終える"}, 9: {"point": "wound", "why": "勝ったせいで柚木の店が潰れる。傷は、勝負の後に来る"}})
case("b", TWELVE, "強さ2の章を続ける。理由あり", rows=flat(2, 5) | {5: {"force": 2}, 4: {"force": 2, "why": "売れない日の長さを、そのまま読ませる"}})
case("b", SEVEN, "章の長さが少しずつ違う", rows={1: {"chars": 12000}, 4: {"chars": 18000}, 6: {"chars": 15000}})
case("b", TWELVE, "傷と空の棚を、1つの章にまとめる", drop=[10], rows={9: {"chars": 14000}})
case("b", TWELVE, "決着の後の日常を、2章に分ける", rows={12: {"chars": 5000}, 11: {"point": "after", "chars": 5000, "force": 3}, 10: {"point": "settle", "force": 6, "chars": 12000}})
case("b", TWELVE, "一部の章だけ、強さを付けた", rows={i: {"force": None} for i in (3, 6, 8, 10)})
case("b", plan([(1, 5000, 3, "葬式の朝"), (2, 4000, 3, "弔辞を書き直す"), (3, 3000, 4, "読み上げない")], "short"), "短編。節目も割合も当てない")
case("b", plan([([12, 1], 2500, 5, "決闘の続き"), ([12, 2], 1500, 2, "包帯")], "episode"), "連載の1話。頭に一番強い所が来る")
case("b", plan([(1, 1200, 5, "開幕の戦い"), (2, 1500, 1, "街を歩く"), (3, 900, 2, "依頼")], "game"), "台本の1章", form="game")

if __name__ == "__main__":
    (Path(__file__).parent / "cases.json").write_text(json.dumps(CASES, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for w in "ab":
        print(w, "壊した", sum(c["world"] == w and bool(c["want"]) for c in CASES), "正しい", sum(c["world"] == w and not c["want"] for c in CASES))
