"""筋の案の検査に使う、正しい案と、傷を1つ付けた案。cases.json を作り直す時だけ動かす。

shown の5本は、読者が実際に感想をくれた話を、筋の形に直した物（感想は docs/PLAN.md）。
"""
import copy
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def step(who, do, but="", shows=(), uses=(), stops=None):
    return {"who": who, "do": do, **({"but": but} if but else {}), **({"shows": list(shows)} if shows else {}), **({"uses": list(uses)} if uses else {}), **({"stops": stops} if stops else {})}


def plan(pitch, hero, wants, loses, steps, end, cost="", foe="", rules=()):
    return dict(id="x", pitch=pitch, hero=hero, wants=wants, loses=loses, steps=steps, end=end, **({"cost": cost} if cost else {}), **({"foe": foe} if foe else {}), **({"rules": list(rules)} if rules else {}))


GOOD = {
    "yard": plan("影を槍で刺されると体に穴があく中庭を、囚人が門まで走る。渡れなければ、村の年寄りが朝に吊られる。", "二十七番", "門を開けて仲間を出す", "村長の命", [
        step("二十七番", "夕飯の水を飲まずに窓の外へ垂らし、毛布をかける", shows=["凍った壁"]), step("二十七番", "灯の来る間を数えて走る"), step("所長", "笛で灯の間を変え、腿を刺す", stops=2),
        step("二十七番", "皿を鏡にして背中から照らすつもりだったと見せる", shows=["皿"]), step("所長", "皿はもう集めたと告げる", stops=4),
        step("二十七番", "立って槍を誘い、仲間に毛布をはがさせる", "皿はおとりで、壁そのものが鏡だった", uses=["凍った壁", "皿"]), step("二十七番", "門へ行かず、鍵束を持って仲間の牢へ戻る")],
        "暗い庭で、四十人が格子を叩いて場所を教える", "自分だけなら逃げられた時間", "所長", ["槍で影を刺すと、体の同じ所に穴があく"]),
    "locker": plan("駅の忘れ物係が、三年引き取り手のない傘を捨てる日に、持ち主を名乗る客が二人来る。渡す相手を間違えると、傘は二度と戻らない。", "係の七瀬", "本当の持ち主へ渡す", "傘を待っている人の約束", [
        step("係の七瀬", "傘の骨に巻かれた糸を、不細工だと笑いながら台帳に描く", shows=["糸の巻き方"]), step("係の七瀬", "柄の傷を尋ねて、二人を見分けようとする"), step("老紳士", "台帳の貼り紙を先に読んでいて、傷を言い当てる", stops=2),
        step("係の七瀬", "靴ひもをほどいて、二人に結び直してもらう", "糸と同じ巻き方をしたのは、傘は要らないと言った連れの少女だった", uses=["糸の巻き方"]), step("係の七瀬", "規則を破って、少女に傘を渡す")],
        "晴れた改札を、少女が傘を差して出ていく", "係の席", "老紳士"),
    "soup": plan("味のしなくなった料理人が、店を継ぐ試験の鍋を任される。ばれれば、店は人手に渡る。", "料理人の巴", "父の店を守る", "店", [
        step("料理人の巴", "鍋の音だけを頼りに火を落とす", shows=["鍋の音"]), step("弟の圭", "毎朝の味見で、わざと違う感想を言う", shows=["弟の嘘"]),
        step("料理人の巴", "弟の感想どおりに塩を足す", "弟は、姉の舌のことをとっくに知っていて、嘘で合図を送っていた", uses=["弟の嘘"]), step("料理人の巴", "審査の席で、味が分からないと自分から言う")],
        "二人が並んで、鍋の音を聞いている", "一人で継ぐ資格"),
    "relay": plan("山火事の村から、電話の切れた隣村へ、子どもが手紙を運ぶ。日暮れまでに着かないと、橋が落とされる。", "ヨリ", "橋を落とすのを待ってもらう", "取り残された村の人", [
        step("ヨリ", "郵便屋の重い鞄を、文句を言いながら担ぐ", shows=["濡れた手紙の束"]), step("見張りの蓮司", "子どもの手紙は信用しないと突き返す", shows=["見張り台の鐘"]), step("ヨリ", "川づたいに回り込む"),
        step("見張りの蓮司", "先回りして、川の道をふさぐ", stops=3), step("ヨリ", "手紙を全部、火にくべる", "濡れた紙の白い煙が、信じてもらえなかった言葉の代わりに空へ上がる", uses=["濡れた手紙の束"]), step("ヨリ", "橋の真ん中に座って動かない")],
        "橋の両側で、火のついた松明が下ろされる", "預かった村じゅうの手紙", "見張りの蓮司"),
}
SHOWN = {
    "losers": (plan("負け屋と無敗の王者が、どちらも負けたくて決闘する。十数えるまで寝ていた方が負けで、わざとだとばれると縛り首になり、勝ち数は倒した人が引き継ぎ、百勝すると城から出られない。", "モズ", "負ける", "首", [
        step("モズ", "わざと左肩を斬らせる", shows=["息を吐く癖"]), step("イルマ", "先に倒れてみせる", stops=1), step("モズ", "倒れる途中で踏みとどまる", "いつもの負け方が、勝つ技になる", uses=["息を吐く癖"]), step("モズ", "親方に、次の賭けを持ちかける")],
        "同じ負け屋の先輩が、次の相手に決まる", "骨", "イルマ", ["十数えるまで立たなければ負け", "わざとは縛り首", "勝ち数は引き継ぐ", "百勝で城に閉じ込められる"]), ["many_rules"]),
    "train": (plan("落ちた橋へ向かう列車を、連結手が屋根づたいに止めに走る。止められなければ、二百人が谷へ落ちる。", "テツ", "列車を止める", "二百人の命", [
        step("テツ", "屋根を先頭へ走る", shows=["風の力"]), step("風使い", "ブレーキを先に壊しておく", stops=1), step("テツ", "体を縛り、相手を挑発して全力の風を受ける", "敵の風が、列車を止める", uses=["風の力"]), step("テツ", "落ちてきた敵を鎖で捕まえる")],
        "敵が鎖にぶら下がっている", "腰の骨", "風使い"), ["foe_blunder"]),
}
OBVIOUS = ["幼い妹が真犯人だった", "すべて夢の中の出来事だった", "隕石を二人の合体魔法で砕く"]


def broken(p):
    """→ [(付けた傷, 鳴るべき規則, 案)]"""
    out = []

    def cut(why, want, change):
        q = copy.deepcopy(p)
        change(q)
        out.append((why, want, q))

    turn = next(n for n, s in enumerate(p["steps"]) if s.get("but"))
    cut("外れ方を消す", ["smooth"], lambda q: [s.pop("but", 0) for s in q["steps"]])
    cut("外れ方の元を書かない", ["unearned"], lambda q: q["steps"][turn].pop("uses"))
    cut("答えになる物を見せておかない", ["unearned"], lambda q: [s.pop("shows", 0) for s in q["steps"]])
    cut("答えになる物を、使った後で見せる", ["unearned"], lambda q: (q["steps"][-1].update(shows=q["steps"][turn]["uses"]), [s.pop("shows", 0) for s in q["steps"][:-1]]))
    cut("奇跡で解く", ["luck"], lambda q: q["steps"][turn].update(but="奇跡が起きて、すべてが片づく"))
    cut("眠っていた力で解く", ["luck"], lambda q: q["steps"][-1].update(do="眠っていた力に目覚めて、全部を終わらせる"))
    cut("最後に、ほかの人が決める", ["passive_end"], lambda q: q["steps"][-1].update(who="通りがかりの役人"))
    cut("決まりを3つに増やす", ["many_rules"], lambda q: q.update(rules=["一つ目", "二つ目", "三つ目"]))
    cut("2文で話せない", ["long_pitch"], lambda q: q.update(pitch=q["pitch"] + "しかも昔の約束がある。さらに王家の血筋もからむ。"))
    cut("払う物が無い", ["no_cost"], lambda q: q.pop("cost"))
    if p.get("foe"):
        cut("相手が何もつぶさない", ["idle_foe"], lambda q: [s.pop("stops", 0) for s in q["steps"]])
        cut("相手が油断して負ける", ["foe_blunder"], lambda q: q["steps"][turn].update(but="勝ったと思った相手が油断して、背中を見せる"))
        cut("相手が頭に血をのぼらせる", ["foe_blunder"], lambda q: q["steps"][-1].update(do="頭に血がのぼった相手の横を、すり抜ける"))
    return out


def cases():
    out = [dict(id=k, world="good", why="", want=[], plan=p) for k, p in GOOD.items()]
    out += [dict(id=k, world="shown", why="読者の感想で落ちた", want=want, plan=p) for k, (p, want) in SHOWN.items()]
    return out + [dict(id=f"{k}-{n}", world="cut", why=why, want=want, plan=q) for k, p in GOOD.items() for n, (why, want, q) in enumerate(broken(p), 1)]


if __name__ == "__main__":
    (HERE / "cases.json").write_text(json.dumps(cases(), ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
