# 試し
define h = Character("ハル", color="#fff")
define n2 = Character('津久井')
default trust = 0
default told = False
image bg shop = "shop.png"

label start:
    scene bg shop with fade
    h "断るよ。" id start_01
    n2 happy "まだ何も\"言って\"ません。"
    "時計が{b}十時{/b}を打つ。"
    "駅長" "失礼。"
    extend "お邪魔します。"
    menu ask:
        "どう切り出す？"
        "証拠を見せる" if trust >= 0:
            $ told = True
            $ trust += 1
            n2 "三日調べました。"
        "帰る":
            jump leave
    if told and trust > 0:
        h "……見せな。"
    elif trust == 0:
        pass
    else:
        h "閉店だよ。"
    call shop_scene
    show haru smile at left

label after:
    "灯が落ちた。
     続きの行。"
    if not told:
        jump ask
    return

label leave:
    h "気をつけて。"
    $ name = renpy.input("?")
    return
