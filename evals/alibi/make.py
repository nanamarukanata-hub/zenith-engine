"""時間割の検査の問題を作る。検査を書く前に、正しい作品2つと、壊した所を決めた。

a は調整用、b は確認用。b は、a で決まりを固めた後に測る。人物も出来事も、このために作った架空のもの。
"""
import json
from pathlib import Path

HERE = Path(__file__).parent


def world(title, places, roads, people, facts, events, says, cards):
    return {"zenith.json": dict(schema=2, title=title, form="novel", person="third", style="三人称一元、常体。", length=[1, 9000]),
            "canon/people.json": dict(people=people), "canon/facts.json": dict(facts=facts),
            "canon/clock.json": dict(places=places, roads=roads, events=events, says=says), **{f"plan/{c['id']}.json": c for c in cards}}


def card(key, at, time, place, cast, **more):
    return dict(id=key, at=at, time=time, place=place, pov=cast[0], cast=cast, goal="話を聞く", turn="分かることが増える", stop="部屋を出る",
                beats=[dict(id="b1", who=cast[0], do="話を聞く")], **more)


A = world("潮見荘の夜",
    dict(inn=dict(name="潮見荘", within=1), hall={"name": "大広間", "in": "inn"}, study={"name": "書斎", "in": "inn"}, kitchen={"name": "厨房", "in": "inn"},
         boat=dict(name="舟小屋"), light=dict(name="灯台"), station=dict(name="駅", aka=["停車場"])),
    [{"from": "inn", "to": "boat", "minutes": 8}, {"from": "boat", "to": "light", "minutes": 12}, {"from": "inn", "to": "station", "minutes": 25, "by": {"車": 8}}],
    dict(satomi=dict(name="里見"), kuga=dict(name="久我"), hayase=dict(name="早瀬"), chiyo=dict(name="千代"), miyoshi=dict(name="三好")),
    [dict(id="keys", text="書斎の鍵は二本ある。", about="書斎の鍵", value="二本", known=["kuga", "miyoshi", "chiyo"]),
     dict(id="killer", text="三好を刺したのは久我である。", known=["kuga"], secret=dict(words=["久我が刺した"], cover="久我は、三好の話になると右手を隠す。")),
     dict(id="rope", text="舟の綱を切ったのは早瀬である。", known=["hayase"], secret=dict(words=["早瀬が切った"], cover="早瀬の袖に、麻のくずが付いている。")),
     dict(id="empty", text="八時の大広間には、誰もいなかった。", known=["chiyo"]),
     dict(id="hemp", text="早瀬の袖に、麻のくずが付いていた。", known=["satomi", "chiyo"])],
    [dict(id="dinner", time="D1 18:00", until="D1 18:40", place="hall", who=["satomi", "kuga", "hayase", "chiyo", "miyoshi"], do="夕食"),
     dict(id="quarrel", time="D1 19:05", until="D1 19:15", place="study", who=["miyoshi", "kuga"], do="三好と久我が言い争う"),
     dict(id="cut", time="D1 19:30", until="D1 19:35", place="boat", who=["hayase"], do="早瀬が舟の綱を切る"),
     dict(id="stab", time="D1 20:00", until="D1 20:05", place="study", who=["kuga", "miyoshi"], do="久我が三好を刺す", dead=["miyoshi"]),
     dict(id="wash", time="D1 20:00", until="D1 20:20", place="kitchen", who=["chiyo"], do="千代が皿を洗う"),
     dict(id="back", time="D1 20:30", place="hall", who=["hayase", "chiyo"], do="早瀬が戻り、千代と会う"),
     dict(id="found", time="D1 20:40", place="study", who=["chiyo"], do="千代が三好を見つける")],
    [dict(id="s-chiyo", who="chiyo", text="八時は、厨房で皿を洗っていました", time="D1 20:00", place="kitchen"),
     dict(id="s-voice", who="chiyo", text="七時過ぎに、書斎で言い争う声がしました", time="D1 19:05", event="quarrel"),
     dict(id="s-kuga", who="kuga", text="八時には、大広間にいました", time="D1 20:00", place="hall", kind="lie", why="刺したことを隠す", broken=["empty"]),
     dict(id="s-hayase", who="hayase", text="七時半は、灯台にいました", time="D1 19:30", place="light", kind="lie", why="綱を切ったことを隠す", broken=["hemp"])],
    [card("c01s1", [1, 1], "D1 21:00", "大広間", ["satomi", "kuga", "hayase", "chiyo"], until="D1 21:20"),
     card("c01s2", [1, 2], "D1 21:40", "舟小屋", ["satomi", "hayase"]),
     card("c02s1", [2, 1], "D1 22:20", "書斎", ["satomi", "kuga"], until="D1 22:50",
          mislead=[dict(fact="keys", to=["satomi", "reader"], **{"as": "書斎の鍵は一本しかない"}, by="kuga", kind="lie", why="合鍵で入れたことを隠す")]),
     card("c02s2", [2, 2], "D2 06:30", "灯台", ["satomi", "hayase"], reveal=[dict(fact="rope", to=["satomi", "reader"])]),
     card("c03s1", [3, 1], "D2 09:00", "大広間", ["satomi", "kuga", "hayase", "chiyo"],
          reveal=[dict(fact="keys", to=["satomi", "reader"]), dict(fact="empty", to=["satomi", "reader"]), dict(fact="hemp", to=["reader"]), dict(fact="killer", to=["satomi", "reader"])])])

B = world("雲雀号の航路",
    dict(ship=dict(name="雲雀号", within=2), bridge={"name": "操舵室", "in": "ship"}, hold={"name": "貨物室", "in": "ship"}, salon={"name": "展望室", "in": "ship"},
         field=dict(name="係留場"), post=dict(name="郵便局"), hotel=dict(name="霧笛ホテル", aka=["ホテル"])),
    [{"from": "ship", "to": "field", "minutes": 6}, {"from": "field", "to": "post", "minutes": 15, "by": {"自転車": 5}}, {"from": "field", "to": "hotel", "minutes": 30, "by": {"馬車": 12}}],
    dict(mirei=dict(name="ミレイ"), tojo=dict(name="東条"), hayama=dict(name="葉山"), otsuki=dict(name="大槻", aka=["船長"])),
    [dict(id="crates", text="貨物室の木箱は九つある。", about="貨物室の木箱", value="九個", known=["otsuki", "hayama"]),
     dict(id="swap", text="積み荷をすり替えたのは葉山である。", known=["hayama"], secret=dict(words=["葉山がすり替えた"], cover="葉山の爪に、封蝋の赤が残っている。")),
     dict(id="wax", text="葉山の爪に、封蝋の赤が残っていた。", known=["tojo"]),
     dict(id="stamp", text="郵便局の消印は、十四時二十分だった。", known=["mirei"])],
    [dict(id="load", time="1931-05-02 13:00", until="1931-05-02 13:40", place="hold", who=["otsuki", "hayama", "tojo"], do="積み込み"),
     dict(id="mail", time="1931-05-02 14:20", place="post", who=["mirei"], do="ミレイが電報を打つ"),
     dict(id="switch", time="1931-05-02 14:10", until="1931-05-02 14:25", place="hold", who=["hayama"], do="葉山が木箱をすり替える"),
     dict(id="watch", time="1931-05-02 14:00", until="1931-05-02 15:00", place="bridge", who=["otsuki"], do="大槻が当直に立つ"),
     dict(id="lunch", time="1931-05-02 14:30", until="1931-05-02 15:10", place="hotel", who=["tojo"], do="東条がホテルで人と会う"),
     dict(id="sail", time="1931-05-02 16:00", place="salon", who=["mirei", "tojo", "hayama"], do="出航を見る")],
    [dict(id="s-otsuki", who="otsuki", text="二時からは、操舵室を離れておらん", time="1931-05-02 14:30", place="bridge"),
     dict(id="s-mirei", who="mirei", text="二時二十分に、電報を打ちました", time="1931-05-02 14:20", event="mail"),
     dict(id="s-hayama", who="hayama", text="二時二十分は、展望室で本を読んでいた", time="1931-05-02 14:20", place="salon", kind="lie", why="すり替えを隠す", broken=["wax"]),
     dict(id="s-tojo", who="tojo", text="ホテルに着いたのは三時だ", time="1931-05-02 15:00", event="lunch", edge="start", kind="mistake", why="時計が遅れていた", broken=["stamp"])],
    [card("c01s1", [1, 1], "1931-05-02 20:00", "展望室", ["tojo", "mirei", "hayama", "otsuki"], until="1931-05-02 20:30"),
     card("c01s2", [1, 2], "1931-05-02 20:40", "貨物室", ["tojo", "hayama"],
          mislead=[dict(fact="crates", to=["tojo", "reader"], **{"as": "貨物室の木箱は八つ"}, by="hayama", kind="lie", why="一つ足したことを隠す")]),
     card("c02s1", [2, 1], "1931-05-03 07:00", "操舵室", ["tojo", "otsuki"]),
     card("c02s2", [2, 2], "1931-05-03 08:00", "展望室", ["tojo", "mirei", "hayama", "otsuki"],
          reveal=[dict(fact="crates", to=["tojo", "mirei", "reader"]), dict(fact="wax", to=["mirei", "reader"]), dict(fact="stamp", to=["tojo", "reader"]), dict(fact="swap", to=["tojo", "mirei", "reader"])])])

CLOCK, NEW = "canon/clock.json", "-"


def ev(key, time, place, who, **more):
    return [CLOCK, "events/-", dict(id=key, time=time, place=place, who=who, do="いる", **more)]


def say(key, who, time, **more):
    return [CLOCK, "says/-", dict(id=key, who=who, text="証言", time=time, **more)]


def plan(world, n, *edits, want=None, why=""):
    return dict(id=f"{world}-p{n:02}", world=world, edits=list(edits), want=want, why=why)


def text(world, n, scene, *lines, want=None, why="", edits=()):
    return dict(id=f"{world}-t{n:02}", world=world, edits=list(edits), scene=scene, lines=[list(x) for x in lines], want=want, why=why)


D1, D2, M2, M3 = "D1 ", "D2 ", "1931-05-02 ", "1931-05-03 "
CASES = [
    # --- a：設計図の壊れ
    plan("a", 1, ["plan/c01s2.json", "time", D1 + "21:25"], want="travel_short", why="5分で8分の道"),
    plan("a", 2, [CLOCK, "events/2/time", D1 + "18:45"], want="travel_short", why="夕食の5分後に舟小屋"),
    plan("a", 3, [CLOCK, "events/1/until", D1 + "19:50"], [CLOCK, "events/3/place", "light"], want="travel_short", why="10分で20分の道"),
    plan("a", 4, ev("x", D1 + "20:10", "hall", ["chiyo"]), want="two_places", why="皿を洗っている間に大広間"),
    plan("a", 5, ["plan/c01s1.json", "until", D1 + "21:50"], want="two_places", why="前の場面が終わる前に次の場所"),
    plan("a", 6, [CLOCK, "events/5/who", ["hayase", "chiyo", "miyoshi"]], want="dead_moves", why="刺された後に大広間"),
    plan("a", 7, ["plan/c01s1.json", "cast", ["satomi", "kuga", "hayase", "chiyo", "miyoshi"]], want="dead_moves", why="死んだ人が場面に出る"),
    plan("a", 8, [CLOCK, "says/0/place", "study"], want="testimony_off", why="厨房にいた人の証言が書斎"),
    plan("a", 9, [CLOCK, "says/1/time", D1 + "19:40"], want="testimony_off", why="言い争いは19:05"),
    plan("a", 10, [CLOCK, "says/2/kind", None], [CLOCK, "says/2/why", None], [CLOCK, "says/2/broken", None], want="testimony_off", why="嘘と書いていない"),
    plan("a", 11, [CLOCK, "says/3/kind", None], [CLOCK, "says/3/why", None], [CLOCK, "says/3/broken", None], want="testimony_off", why="嘘と書いていない"),
    plan("a", 12, [CLOCK, "says/2/place", "study"], want="testimony_fits", why="嘘のはずが本当"),
    plan("a", 13, [CLOCK, "says/2/broken", None], want="lie_unbroken", why="見破る手がかりが無い"),
    plan("a", 14, [CLOCK, "says/3/broken", ["rope2"]], ["canon/facts.json", "facts/-", dict(id="rope2", text="早瀬は、綱を海へ捨てた。", known=["hayase"])], want="lie_unbroken", why="手がかりを本人しか知らない"),
    plan("a", 15, ["plan/c02s1.json", "mislead/0/by", "kuga"], ["canon/facts.json", "facts/0/known", ["miyoshi", "chiyo"]], want="lie_unaware", why="久我は本当の数を知らない"),
    plan("a", 16, ["plan/c03s2.json", "", card("c03s2", [3, 2], D2 + "10:00", "大広間", ["satomi", "kuga"], mislead=[dict(fact="keys", to=["satomi"], **{"as": "鍵は一本"}, by="kuga", kind="lie", why="ごまかす")])], want="belief_known", why="もう本当の数を知っている"),
    plan("a", 17, ["plan/c03s1.json", "reveal/0", None], want="belief_open", why="読者の思い込みが、最後まで解けない"),
    plan("a", 18, ev("x", D1 + "19:20", "station", ["kuga"], by="車"), want="travel_short", why="5分で、車でも8分の道"),
    plan("a", 19, ev("x", D1 + "19:45", "light", ["hayase"]), want="travel_short", why="10分で12分の道"),
    plan("a", 20, ev("x", D1 + "19:30", "light", ["kuga"]), want="travel_short", why="道をつないで20分"),
    plan("a", 21, say("x", "kuga", D1 + "20:00", place="study", **{"not": True}), want="testimony_off", why="行っていない、が嘘と書かれていない"),
    plan("a", 22, say("x", "chiyo", D1 + "19:30", place="hall", whom="hayase"), want="testimony_off", why="早瀬は舟小屋"),
    # --- a：正しい設計図
    plan("a", 40, why="元のまま"),
    plan("a", 41, ["plan/c01s2.json", "time", D1 + "21:28"], why="ちょうど8分"),
    plan("a", 42, ev("x", D1 + "19:24", "station", ["kuga"], by="車"), ev("y", D1 + "19:40", "hall", ["kuga"], by="車"), why="車なら間に合う"),
    plan("a", 43, ev("x", D1 + "19:38", "light", ["hayase"], by="舟"), why="道の分からない乗り物"),
    plan("a", 44, ["plan/c02s2.json", "time", "D0 06:30"], why="昔の場面を後から読ませる"),
    plan("a", 45, [CLOCK, "events/6/time", D1 + "20:31"], why="同じ建物の中は1分"),
    plan("a", 46, [CLOCK, "says/0/time", D1 + "20:03"], why="数分のずれ"),
    plan("a", 47, [CLOCK, "says/1/time", D1 + "19:00"], why="七時過ぎ、の幅"),
    plan("a", 48, say("x", "hayase", D1 + "20:00", place="boat"), why="誰も見ていないが、行ける"),
    plan("a", 49, say("x", "chiyo", D1 + "20:00", place="study", **{"not": True}), why="本当に行っていない"),
    plan("a", 50, ev("x", "D1", "station", ["kuga"]), why="時刻の無い出来事は比べない"),
    plan("a", 51, [CLOCK, "roads/0", None], ["plan/c01s2.json", "time", D1 + "21:21"], why="道のりを書いていない"),
    plan("a", 52, ["plan/c02s1.json", "mislead/0/kind", "mistake"], ["plan/c02s1.json", "mislead/0/by", None], ["plan/c02s1.json", "mislead/0/why", "里見の数えまちがい"], why="思い違い"),
    plan("a", 53, ev("x", D1 + "18:20", "inn", ["satomi"]), why="大広間は潮見荘の中"),
    # --- a：本文の壊れ
    text("a", 1, "c01s1", ("chiyo", "八時には、舟小屋におりました"), want="testimony_off"),
    text("a", 2, "c01s1", ("chiyo", "七時半ごろ、早瀬さんを大広間で見かけました"), want="testimony_off"),
    text("a", 3, "c01s1", ("hayase", "八時半は、灯台にいました"), want="testimony_off"),
    text("a", 4, "c01s1", ("", "八時、久我は灯台にいた。"), want="testimony_off"),
    text("a", 5, "c01s1", ("satomi", "六時には、もう駅にいました"), want="testimony_off"),
    text("a", 6, "c01s1", ("kuga", "七時十分なら、駅にいた"), want="testimony_off"),
    text("a", 7, "c01s1", ("chiyo", "午後八時十分に、厨房には行っていません"), want="testimony_off"),
    text("a", 8, "c01s1", ("hayase", "大広間から灯台まで、歩いて五分です"), want="road_mismatch"),
    text("a", 9, "c01s2", ("", "舟小屋から灯台までは、歩いて三分だった。"), want="road_mismatch"),
    text("a", 10, "c01s1", ("hayase", "書斎の鍵は三本あります"), want="number_conflict"),
    text("a", 11, "c03s1", ("chiyo", "書斎の鍵は一本しかありません"), want="number_conflict"),
    text("a", 12, "c03s1", ("", "書斎の鍵は一本しかなかった。"), want="number_conflict", why="もう本当の数が分かっている"),
    text("a", 13, "c03s1", ("satomi", "昨日の八時、久我さんは駅にいましたね"), want="testimony_off"),
    text("a", 14, "c01s1", ("kuga", "19時10分には、舟小屋に着いていた"), want="testimony_off"),
    text("a", 15, "c01s1", ("chiyo", "八時十分には、三好様が大広間にいらっしゃいました"), want="testimony_off", why="死んだ後"),
    text("a", 16, "c01s1", ("hayase", "六時半に大広間を出て、七時には駅にいましたよ"), want="testimony_off", why="七時半は舟小屋。車でも8分なので着けるが、六時半の夕食の途中"),
    # --- a：正しい本文
    text("a", 40, "c01s1", ("kuga", "八時には、大広間にいました"), why="決めてある嘘"),
    text("a", 41, "c01s1", ("hayase", "七時半は、灯台にいました"), why="決めてある嘘"),
    text("a", 42, "c01s1", ("chiyo", "八時は、厨房で皿を洗っていました")),
    text("a", 43, "c01s1", ("chiyo", "七時過ぎに、書斎で言い争う声がしました")),
    text("a", 44, "c01s1", ("satomi", "八時に書斎にいたのは、誰ですか")),
    text("a", 45, "c01s1", ("satomi", "明日の八時に、駅へ行きます")),
    text("a", 46, "c01s1", ("satomi", "久我さんは八時に駅にいたと言っていました")),
    text("a", 47, "c01s1", ("satomi", "もし八時に久我さんが灯台にいたのなら、話は変わります")),
    text("a", 48, "c01s1", ("chiyo", "八時ごろ、大広間には誰もいませんでした")),
    text("a", 49, "c02s1", ("kuga", "書斎の鍵は一本しかありません"), why="決めてある嘘"),
    text("a", 50, "c02s2", ("satomi", "書斎の鍵は一本です"), why="思い込んだまま話す"),
    text("a", 51, "c02s2", ("", "書斎の鍵は一本しかない。里見はそう書いた手帳を閉じた。"), why="視点の人物の思い込み"),
    text("a", 52, "c01s1", ("hayase", "大広間から舟小屋まで、歩いて八分です")),
    text("a", 53, "c01s1", ("kuga", "車なら、駅まで十分もかかりません")),
    text("a", 54, "c01s1", ("satomi", "八時に、早瀬さんはどこにいましたか")),
    text("a", 55, "c03s1", ("chiyo", "書斎の鍵は二本ございます")),
    text("a", 56, "c01s1", ("satomi", "九時までに駅にいないと、汽車に乗れません")),
    text("a", 57, "c01s1", ("kuga", "六時に、大広間で食事をしました")),
    text("a", 58, "c01s1", ("", "柱時計が八時を指したまま止まっている。大広間にいた全員が、それを見ていた。")),
    text("a", 59, "c01s1", ("chiyo", "去年の夏は、八時に灯台で花火を見ました")),
    # --- b：設計図の壊れ
    plan("b", 1, [CLOCK, "events/4/time", M2 + "13:55"], want="travel_short"),
    plan("b", 2, [CLOCK, "events/1/until", M2 + "15:50"], want="travel_short", why="10分で21分の道"),
    plan("b", 3, ev("x", M2 + "14:30", "hold", ["otsuki"]), want="two_places"),
    plan("b", 4, [CLOCK, "events/2/dead", ["hayama"]], want="dead_moves"),
    plan("b", 5, [CLOCK, "says/0/place", "hold"], want="testimony_off"),
    plan("b", 6, [CLOCK, "says/1/time", M2 + "14:50"], want="testimony_off"),
    plan("b", 7, [CLOCK, "says/3/kind", None], [CLOCK, "says/3/why", None], [CLOCK, "says/3/broken", None], want="testimony_off"),
    plan("b", 8, [CLOCK, "says/3/time", M2 + "14:30"], want="testimony_fits"),
    plan("b", 9, [CLOCK, "says/2/broken", ["swap2"]], ["canon/facts.json", "facts/-", dict(id="swap2", text="偽の木箱は葉山が作った。", known=["hayama"])], want="lie_unbroken"),
    plan("b", 10, ["plan/c01s2.json", "mislead/0/by", "tojo"], ["plan/c01s2.json", "mislead/0/to", ["hayama", "reader"]], want="lie_unaware"),
    plan("b", 11, ["plan/c01s2.json", "mislead/0/to", ["hayama"]], ["plan/c01s2.json", "mislead/0/by", "hayama"], want="belief_known"),
    plan("b", 12, ["plan/c02s2.json", "reveal/0", None], want="belief_open"),
    plan("b", 13, ev("x", M2 + "13:52", "post", ["tojo"], by="自転車"), want="travel_short", why="船を降りる6分は歩き、自転車で5分"),
    plan("b", 14, ["plan/c01s2.json", "place", "霧笛ホテル"], want="travel_short"),
    plan("b", 15, say("x", "mirei", M2 + "14:20", whom="tojo", place="hold"), want="testimony_off", why="10分後にはホテルにいる"),
    # --- b：正しい設計図
    plan("b", 40), plan("b", 41, ["plan/c01s2.json", "time", M2 + "20:32"], why="船の中は2分"),
    plan("b", 42, ev("x", M2 + "15:00", "salon", ["mirei"]), why="郵便局から21分"),
    plan("b", 43, [CLOCK, "events/4/by", "馬車"], [CLOCK, "events/4/time", M2 + "14:05"], why="馬車なら18分"),
    plan("b", 44, say("x", "tojo", M2 + "14:30", place="hotel")), plan("b", 45, say("x", "otsuki", M2 + "14:20", place="hold", **{"not": True})),
    plan("b", 46, say("x", "mirei", M2 + "13:00", place="hotel"), why="確かめる物が無い"),
    plan("b", 47, [CLOCK, "says/3/broken", ["wax", "stamp"]]), plan("b", 48, ev("x", "1931-05-02", "hotel", ["otsuki"])),
    plan("b", 49, ["plan/c02s1.json", "time", "1931-05-01 07:00"], why="前の日へ戻る場面"),
    # --- b：本文の壊れ
    text("b", 1, "c01s1", ("otsuki", "二時半には、貨物室を見回っていた"), want="testimony_off"),
    text("b", 2, "c01s1", ("mirei", "東条さんなら、一時ごろ郵便局で会いましたよ"), want="testimony_off"),
    text("b", 3, "c01s1", ("tojo", "午後二時四十分には、係留場へ戻っていた"), want="testimony_off"),
    text("b", 4, "c01s1", ("", "十四時二十分、葉山はホテルにいた。"), want="testimony_off"),
    text("b", 5, "c02s2", ("mirei", "きのうの四時に、葉山さんは係留場にいたはずです。私は見ました"), want=None, why="はず、は推測"),
    text("b", 6, "c02s2", ("mirei", "昨日の一時半、船長は霧笛ホテルにいらっしゃいました"), want="testimony_off"),
    text("b", 7, "c01s2", ("tojo", "係留場から郵便局まで、徒歩で四十分はかかる"), want="road_mismatch"),
    text("b", 8, "c01s1", ("", "係留場から霧笛ホテルまでは、馬車で三分だった。"), want="road_mismatch"),
    text("b", 9, "c02s2", ("otsuki", "貨物室の木箱は、七個だ"), want="number_conflict"),
    text("b", 10, "c02s2", ("tojo", "貨物室の木箱は、八個だった"), want="testimony_none", why="本当の数を聞く場面なので、どちらとも決めない"),
    text("b", 11, "c01s1", ("hayama", "二時十五分、郵便局に入った"), want="testimony_off"),
    text("b", 12, "c01s1", ("mirei", "二時二十分に、郵便局には行っていません"), want="testimony_off"),
    # --- b：正しい本文
    text("b", 40, "c01s1", ("hayama", "二時二十分は、展望室で本を読んでいた")), text("b", 41, "c01s1", ("otsuki", "二時半は、操舵室にいた")),
    text("b", 42, "c01s1", ("mirei", "二時二十分に、郵便局で電報を打ちました")), text("b", 43, "c01s2", ("hayama", "貨物室の木箱は、八個だ")),
    text("b", 44, "c02s1", ("tojo", "貨物室の木箱は、八個だった"), why="思い込んだまま話す"), text("b", 45, "c01s1", ("tojo", "三時に、霧笛ホテルに着いた"), why="決めてある思い違い"),
    text("b", 46, "c01s1", ("mirei", "二時二十分に、誰が貨物室にいたのですか")), text("b", 47, "c01s1", ("tojo", "係留場からホテルまで、歩けば三十分だ")),
    text("b", 48, "c01s1", ("otsuki", "明日の二時には、係留場に着く")), text("b", 49, "c01s1", ("mirei", "東条さんは二時半にホテルにいたそうです")),
    text("b", 50, "c01s1", ("", "時計は二時半で止まっていた。貨物室の鍵が、その下に掛かっている。")), text("b", 51, "c01s1", ("hayama", "自転車なら、郵便局まで十分とかからない")),
    text("b", 52, "c01s1", ("mirei", "先月は、二時に貨物室で荷を受け取りました")), text("b", 53, "c02s2", ("otsuki", "貨物室の木箱は、九個ある")),
    text("b", 54, "c01s1", ("tojo", "四時には、みんな展望室にいた")),
]
# 確認用を初めて測った時は、証言 s-tojo に edge が無く（書き方がまだ無かった）、そこで鳴った。edge を足したのは、その後。
CASES = [c for c in CASES if c["want"] != "testimony_none"]

if __name__ == "__main__":
    (HERE / "cases.json").write_text(json.dumps(dict(worlds=dict(a=A, b=B), cases=CASES), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for w in "ab":
        mine = [c for c in CASES if c["world"] == w]
        print(w, "壊した", sum(bool(c["want"]) for c in mine), "正しい", sum(not c["want"] for c in mine))
