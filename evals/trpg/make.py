"""卓上ゲームの設定の、わざと壊した例と正しい例を作る。検査を書く前に作った。

    python3 evals/trpg/make.py      cases.json を書き出す
作品 a は決まりを固めるため、作品 b は固めた後に確かめるため。
"""
import json
from pathlib import Path

T = "trpg.json"
FACTS, CLOCK = "canon/facts.json", "canon/clock.json"

A = {
    "zenith.json": {"schema": 2, "title": "潮見荘の夜", "form": "game"},
    "canon/people.json": {"people": {"kuga": {"name": "久我"}, "hayase": {"name": "早瀬"}, "chiyo": {"name": "千代"}, "miyoshi": {"name": "三好"}}},
    FACTS: {"facts": [
        {"id": "keys", "text": "書斎の鍵は二本ある。", "about": "書斎の鍵", "value": "二本", "known": ["kuga", "miyoshi", "chiyo"]},
        {"id": "killer", "text": "三好を刺したのは久我である。", "known": ["kuga"], "secret": {"words": ["久我が刺した", "刺したのは久我"]}},
        {"id": "rope", "text": "舟の綱を切ったのは早瀬である。", "known": ["hayase"], "secret": {"words": ["早瀬が切った", "綱を切ったのは早瀬"]}},
        {"id": "empty", "text": "八時の大広間には、誰もいなかった。", "known": ["chiyo"]},
        {"id": "hemp", "text": "早瀬の袖に、麻のくずが付いていた。", "known": ["chiyo"]},
        {"id": "debt", "text": "三好は久我に金を貸していた。", "known": ["kuga", "miyoshi"], "secret": {"words": ["借用書", "金を借りて"]}}]},
    CLOCK: {
        "places": {"inn": {"name": "潮見荘", "within": 1}, "hall": {"name": "大広間", "in": "inn"}, "study": {"name": "書斎", "in": "inn"},
                   "kitchen": {"name": "厨房", "in": "inn"}, "boat": {"name": "舟小屋"}, "light": {"name": "灯台"}},
        "roads": [{"from": "inn", "to": "boat", "minutes": 8}, {"from": "boat", "to": "light", "minutes": 12}],
        "events": [{"id": "dinner", "time": "D1 18:00", "until": "D1 18:40", "place": "hall", "who": ["kuga", "hayase", "chiyo", "miyoshi"], "do": "夕食"},
                   {"id": "cut", "time": "D1 19:30", "until": "D1 19:35", "place": "boat", "who": ["hayase"], "do": "早瀬が舟の綱を切る"},
                   {"id": "stab", "time": "D1 20:00", "until": "D1 20:05", "place": "study", "who": ["kuga", "miyoshi"], "do": "久我が三好を刺す", "dead": ["miyoshi"]},
                   {"id": "wash", "time": "D1 20:00", "until": "D1 20:20", "place": "kitchen", "who": ["chiyo"], "do": "千代が皿を洗う"}],
        "says": [{"id": "s-kuga", "who": "kuga", "text": "八時には、大広間にいました", "time": "D1 20:00", "place": "hall", "kind": "lie", "why": "刺したことを隠す", "broken": ["empty"]},
                 {"id": "s-chiyo", "who": "chiyo", "text": "八時は、厨房で皿を洗っていました", "time": "D1 20:00", "place": "kitchen"}]},
    T: {
        "system": "Cthulhu7th", "players": [2, 4], "hours": [3, 4], "start": "D1 21:00",
        "intro": "嵐で橋が落ちた夜、潮見荘の主人が書斎で死んでいた。朝まで、誰も出られない。",
        "goal": ["killer", "keys"],
        "spots": [{"id": "sp-hall", "name": "大広間", "place": "hall", "open": "卓には、六人分の皿が残っている。"},
                  {"id": "sp-study", "name": "書斎", "place": "study", "open": "机の前に、三好が倒れている。扉には鍵がかかっていた。"},
                  {"id": "sp-boat", "name": "舟小屋", "place": "boat", "open": "舟が一艘、岸から離れて浮いている。", "needs": ["hemp"]}],
        "clues": [{"id": "c-key", "at": "sp-study", "text": "引き出しの奥に、扉に合う鍵が一本ある。壁の釘にも、同じ鍵が掛かっている。", "gives": ["keys"], "roll": {"skill": "目星"}, "fail": "半時間かけて見つける。その間に、早瀬が部屋の前を通る。"},
                  {"id": "c-chiyo", "who": "chiyo", "text": "「書斎の鍵は二本です。一本は旦那様、一本は帳場に」", "gives": ["keys"]},
                  {"id": "c-empty", "who": "chiyo", "text": "「八時にお茶を運んだら、大広間はどなたもいませんでした」", "gives": ["empty"]},
                  {"id": "c-hemp", "at": "sp-hall", "text": "早瀬の袖口に、麻のくずが付いている。", "gives": ["hemp"]},
                  {"id": "c-rope", "at": "sp-boat", "text": "切り口に、早瀬の小刀の刃こぼれと同じ筋がある。綱を切ったのは早瀬だ。", "gives": ["rope"]},
                  {"id": "c-debt", "at": "sp-study", "text": "帳面の間に、久我の名の借用書がはさんである。", "gives": ["debt"], "roll": {"skill": "図書館", "level": "hard"}},
                  {"id": "c-face", "who": "kuga", "text": "八時の嘘を突きつけると、久我は右手の布をほどく。刺したのは久我だった。", "gives": ["killer"], "needs": ["empty"]},
                  {"id": "c-hand", "at": "sp-study", "text": "三好の爪に残った布は、久我の袖と同じ織りだ。久我が刺した時に、つかまれている。", "gives": ["killer"], "roll": {"skill": "目星"}, "fail": "布を見つけるが、灯が消えて、久我に見られる。"}],
        "handouts": [{"id": "HO1", "name": "借りのある客", "open": "あなたは、主人の三好に呼ばれて来た。", "secret": "あなたは、久我が三好から金を借りていることを知っている。", "knows": ["debt"]},
                     {"id": "HO2", "name": "帳場の手伝い", "open": "あなたは、三日前から潮見荘で働いている。", "secret": "あなたは、書斎の鍵は一本きりだと思っている。",
                      "wrong": [{"fact": "keys", "as": "書斎の鍵は一本しかない", "why": "帳場の鍵を見せてもらっていない"}]}],
        "pieces": [{"id": "p1", "name": "探索者1", "pc": True, "status": {"HP": 12, "MP": 10, "SAN": [55, 99]}, "params": {"STR": 50, "DEX": 60}, "skills": {"目星": 60, "図書館": 45, "聞き耳": 50},
                    "initiative": 60, "lines": ["CC<={SAN} 【正気度ロール】"]},
                   {"id": "p-kuga", "who": "kuga", "status": {"HP": 13}, "skills": {"言いくるめ": 65}, "initiative": 50, "hide": True, "memo": "潮見荘の番頭。",
                    "lines": ["八時には、大広間にいました", "……借用書のことを、どこで"]},
                   {"id": "p-chiyo", "who": "chiyo", "status": {"HP": 9}, "initiative": 40, "memo": "潮見荘の女中。"}],
        "ends": [{"id": "e-true", "name": "夜明け", "needs": ["killer", "keys"], "text": "橋が直る前に、久我が名乗り出る。"},
                 {"id": "e-none", "name": "朝の橋", "text": "橋が直り、全員が別々に帰る。"}]}}

B = {
    "zenith.json": {"schema": 2, "title": "七番艀の火", "form": "game"},
    "canon/people.json": {"people": {"shino": {"name": "東雲"}, "makabe": {"name": "真壁"}, "kaji": {"name": "梶"}, "ume": {"name": "梅津"}}},
    FACTS: {"facts": [
        {"id": "crates", "text": "艀に積んだ木箱は五つだった。", "about": "木箱", "value": "五つ", "known": ["makabe", "ume"]},
        {"id": "fire", "text": "艀に火をつけたのは真壁である。", "known": ["makabe"], "secret": {"words": ["真壁が火をつけた", "火をつけたのは真壁"]}},
        {"id": "empty-box", "text": "木箱の中身は石だった。", "known": ["makabe"], "secret": {"words": ["中身は石", "石が詰ま"]}},
        {"id": "oil", "text": "梶の倉から油の缶が一つ消えていた。", "known": ["kaji"]},
        {"id": "late", "text": "六時の汽笛は、鳴らなかった。", "known": ["ume", "kaji"]},
        {"id": "sister", "text": "東雲は真壁の妹である。", "known": ["shino", "makabe"], "secret": {"words": ["真壁の妹", "兄の真壁"]}}]},
    CLOCK: {
        "places": {"pier": {"name": "桟橋"}, "store": {"name": "倉"}, "office": {"name": "港務所"}, "barge": {"name": "艀"}},
        "roads": [{"from": "pier", "to": "store", "minutes": 6}, {"from": "pier", "to": "office", "minutes": 15}, {"from": "pier", "to": "barge", "minutes": 2}],
        "events": [{"id": "load", "time": "D1 16:00", "until": "D1 17:00", "place": "barge", "who": ["makabe", "ume"], "do": "木箱を積む"},
                   {"id": "steal", "time": "D1 17:20", "place": "store", "who": ["makabe"], "do": "真壁が油を持ち出す"},
                   {"id": "burn", "time": "D1 18:10", "place": "barge", "who": ["makabe"], "do": "真壁が艀に火をつける"},
                   {"id": "tea", "time": "D1 18:00", "until": "D1 18:30", "place": "office", "who": ["ume", "kaji"], "do": "梅津と梶が茶を飲む"}],
        "says": [{"id": "s-mak", "who": "makabe", "text": "六時の汽笛のころは、倉にいました", "time": "D1 18:10", "place": "store", "kind": "lie", "why": "火をつけたことを隠す", "broken": ["late"]},
                 {"id": "s-ume", "who": "ume", "text": "六時過ぎは、港務所で茶を飲んでいた", "time": "D1 18:10", "place": "office"}]},
    T: {
        "system": "DiceBot", "roll": "2D6+{v}>={t}", "players": [3, 5], "hours": [2, 3], "start": "D2 08:00",
        "intro": "昨日の夕方、七番艀が燃えた。港は、昼までに答えが欲しい。",
        "goal": ["fire", "empty-box"],
        "spots": [{"id": "sp-pier", "name": "桟橋", "place": "pier", "open": "焦げた板が、杭のあいだに寄っている。"},
                  {"id": "sp-store", "name": "倉", "place": "store", "open": "棚に、油の缶が並んでいる。"},
                  {"id": "sp-wreck", "name": "沈んだ艀", "place": "barge", "open": "水の底に、箱の角が見える。", "needs": ["crates"]}],
        "clues": [{"id": "k-crates", "who": "ume", "text": "「木箱なら五つだ。おれが数えた」", "gives": ["crates"]},
                  {"id": "k-oil", "at": "sp-store", "text": "棚の埃に、丸い跡が一つだけ残っている。", "gives": ["oil"]},
                  {"id": "k-late", "who": "kaji", "text": "「きのうは汽笛が壊れていてね。六時は鳴らしていない」", "gives": ["late"]},
                  {"id": "k-stone", "at": "sp-wreck", "text": "引き上げた箱に、石が詰まっている。", "gives": ["empty-box"], "roll": {"skill": "水練", "target": 9}, "fail": "息が切れるまで潜り、箱を一つだけ上げる。次の判定に、1を引く。"},
                  {"id": "k-stone2", "at": "sp-pier", "text": "流れ着いた板の間から、小石がこぼれる。箱の中身は石だった。", "gives": ["empty-box"], "needs": ["crates"]},
                  {"id": "k-glove", "at": "sp-pier", "text": "真壁の手袋から、油の匂いがする。火をつけたのは真壁だ。", "gives": ["fire"], "needs": ["oil"]},
                  {"id": "k-lie", "who": "makabe", "text": "汽笛は鳴らなかったと言うと、真壁は黙って燐寸を出す。真壁が火をつけた。", "gives": ["fire"], "needs": ["late"]}],
        "handouts": [{"id": "HO1", "name": "保険の調べ", "open": "あなたは、保険会社から来た。", "secret": "あなたは、木箱は六つだと聞かされている。",
                      "wrong": [{"fact": "crates", "as": "木箱は六つ", "why": "書類の数を、そのまま信じている"}]},
                     {"id": "HO2", "name": "東雲の友", "open": "あなたは、東雲に頼まれて港へ来た。", "secret": "東雲は、真壁の妹だ。あなたは、それを口止めされている。", "knows": ["sister"]}],
        "pieces": [{"id": "q1", "name": "調べ手", "pc": True, "status": {"体力": 10, "気力": [6, 8]}, "skills": {"水練": 2, "聞き込み": 3, "観察": 1}, "initiative": 5, "lines": ["2D6+{観察} 【観察】"]},
                   {"id": "q-mak", "who": "makabe", "status": {"体力": 14}, "skills": {"威圧": 4}, "hide": True, "memo": "荷役の頭。", "lines": ["2D6+{威圧} 【威圧】", "六時の汽笛のころは、倉にいました"]},
                   {"id": "q-shino", "who": "shino", "status": {"体力": 8}, "memo": "港の食堂で働いている。"}],
        "ends": [{"id": "e1", "name": "答えを渡す", "needs": ["fire", "empty-box"], "text": "港は、真壁の名を紙に書く。"},
                 {"id": "e2", "name": "昼の鐘", "text": "鐘が鳴り、書類には失火とだけ残る。"}]}}

CASES = []


def bad(world, want, why, *edits):
    CASES.append(dict(id=f"{world}-x{sum(c['world'] == world and bool(c['want']) for c in CASES) + 1:02}", world=world, want=want, why=why, edits=[list(e) for e in edits]))


def good(world, why, *edits):
    CASES.append(dict(id=f"{world}-o{sum(c['world'] == world and not c['want'] for c in CASES) + 1:02}", world=world, want=None, why=why, edits=[list(e) for e in edits]))


# ---- 作品 a：壊した物
bad("a", "clue_stuck", "鍵の数は、目星に失敗すると誰にも分からない", (T, "clues/0/fail", None), (T, "clues/1", None))
bad("a", "clue_stuck", "犯人への道が、判定1つと、判定で開く場所だけ", (T, "clues/7/fail", None), (T, "clues/2/roll", {"skill": "聞き耳"}), (T, "clues/6/needs", ["empty"]))
bad("a", "clue_never", "解決に要る「借金」を渡す手がかりが無い", (T, "goal", ["killer", "debt"]), (T, "clues/5", None), (T, "handouts/0/knows", []), (T, "handouts/0/secret", "あなたは、三好に恩がある。"))
bad("a", "clue_never", "麻のくずを知るには綱、綱を知るには麻のくずが要る", (T, "goal", ["killer", "rope"]), (T, "clues/3/needs", ["rope"]))
bad("a", "spot_closed", "書いた場所へ、誰も行けない", (T, "clues/3", None))
bad("a", "clue_single", "鍵の数を知る道が1つしかない", (T, "clues/1", None))
bad("a", "table_leak", "全員に渡す紹介文に、犯人が書いてある", (T, "intro", "嵐の夜、久我が刺した三好の死体が、書斎で見つかった。"))
bad("a", "table_leak", "公開のハンドアウトに、借金が書いてある", (T, "handouts/0/open", "あなたは、久我の借用書を持って来た。"))
bad("a", "table_leak", "HO2 の秘密に、HO2 が知らないはずの犯人が書いてある", (T, "handouts/1/secret", "書斎の鍵は一本きりだ。それと、刺したのは久我だ。"))
bad("a", "table_leak", "場所の読み上げに、綱を切った人が書いてある", (T, "spots/2/open", "舟が浮いている。早瀬が切った綱が、杭に残っている。"))
bad("a", "table_leak", "誰でも見られる駒のメモに、借金が書いてある", (T, "pieces/1/memo", "潮見荘の番頭。三好から金を借りている。"))
bad("a", "table_leak", "鍵の手がかりを読むと、犯人まで分かる", (T, "clues/0/text", "鍵が二本ある。久我が刺した後で、掛け直している。"))
bad("a", "piece_open", "編集画面を開ける駒の台詞に、秘密がある", (T, "pieces/1/hide", False))
bad("a", "clue_silent", "犯人を渡す手がかりの文に、犯人が書かれていない", (T, "clues/7/text", "三好の爪に、布の切れはしが残っている。"))
bad("a", "clue_unaware", "早瀬は、大広間が空だったことを知らない", (T, "clues/2/who", "hayase"))
bad("a", "clue_dead", "死んだ三好から話を聞く", (T, "clues/1/who", "miyoshi"))
bad("a", "number_conflict", "千代の話の、鍵の数が違う", (T, "clues/1/text", "「書斎の鍵は三本です。どれも帳場に」"))
bad("a", "number_conflict", "読み上げの、鍵の数が違う", (T, "spots/1/open", "書斎の鍵は一本だけで、それが内側に落ちていた。"))
bad("a", "testimony_off", "千代が八時にいたのは厨房。嘘の印も無い", (T, "clues/2/text", "「八時には、舟小屋にいました」"))
bad("a", "testimony_off", "証言の表の食い違い。嘘の印が無い", (CLOCK, "says/1/place", "boat"))
bad("a", "travel_short", "19:35 に舟小屋、19:38 に書斎。8分の道", (CLOCK, "events/-", {"id": "peek", "time": "D1 19:38", "place": "study", "who": ["hayase"], "do": "早瀬がのぞく"}))
bad("a", "lie_closed", "久我の嘘を見破る「大広間は空」を、参加者が知る道が無い", (T, "clues/2", None), (T, "clues/6/needs", []))
bad("a", "wrong_stays", "HO2 の思い違いが、最後まで解けない", (T, "goal", ["killer"]), (T, "clues/0", None), (T, "clues/0", None), (T, "ends/0/needs", ["killer"]))
bad("a", "end_closed", "借金が分からないと着けない結末。借金を渡す手がかりが無い", (T, "ends/0/needs", ["killer", "debt"]), (T, "clues/5", None), (T, "handouts/0/knows", []), (T, "handouts/0/secret", "あなたは、三好に恩がある。"))
bad("a", "end_none", "何も解けなかった時の結末が無い", (T, "ends/1", None))
bad("a", "label_missing", "駒に無い「心理学」を呼んでいる", (T, "pieces/0/lines", ["CC<={心理学} 【心理学】"]))
bad("a", "label_twice", "DEX がステータスと能力値の両方にある", (T, "pieces/0/status/DEX", 60))
bad("a", "status_many", "一覧に出るのは8つまで", (T, "pieces/0/status", {"HP": 1, "MP": 1, "SAN": 1, "A": 1, "B": 1, "C": 1, "D": 1, "E": 1, "F": 1}))
bad("a", "skill_absent", "誰も持っていない技能で判定させる", (T, "clues/0/roll/skill", "鍵開け"))
bad("a", "roll_format", "全角の数字と記号は、BCDice が読めない", (T, "pieces/0/lines", ["ＣＣ＜＝５０ 【幸運】"]))
bad("a", "roll_format", "判定と名前の間に空きが無いと、BCDice が読めない", (T, "pieces/0/lines", ["CC<={SAN}【正気度ロール】"]))
bad("a", "value_range", "百分率の技能が、150", (T, "pieces/0/skills/目星", 150))
bad("a", "value_range", "現在値が、最大値より大きい", (T, "pieces/0/status/SAN", [80, 60]))
bad("a", "clue_unaware", "早瀬は、鍵の数を知らない", (T, "clues/1/who", "hayase"), (T, "clues/1/text", "「書斎の鍵は二本ですよ」"))

# ---- 作品 a：正しい物
good("a", "そのまま")
good("a", "判定なしの手がかりなら、失敗の扱いは要らない", (T, "clues/0/roll", None), (T, "clues/0/fail", None))
good("a", "判定つきの道が、別々に3つある", (T, "clues/0/fail", None), (T, "clues/1/roll", {"skill": "聞き耳"}),
     (T, "clues/-", {"id": "c-key3", "at": "sp-hall", "text": "帳場の板に、書斎の鍵を掛ける釘が二つある。", "gives": ["keys"], "roll": {"skill": "目星"}}))
good("a", "鍵が一本、机にある。もう一本は別の所にある", (T, "clues/0/text", "机の上に、書斎の鍵が一本置いてある。もう一本は、壁の釘に掛かっている。"))
good("a", "犯人の名を、伏せたまま匂わせる", (T, "spots/1/open", "机の前に、三好が倒れている。久我は、扉から離れない。"))
good("a", "HO1 は借金を知っているので、秘密に書いてよい", (T, "handouts/0/secret", "あなたは、久我の借用書を見たことがある。"))
good("a", "場所を開ける事実は、その場所で使ってよい", (T, "spots/2/needs", ["rope"]), (T, "spots/2/open", "早瀬が切った綱の先に、舟が浮いている。"), (T, "clues/4/at", "sp-hall"))
good("a", "久我が、決めてある嘘を言う", (T, "clues/-", {"id": "c-lie", "who": "kuga", "text": "「八時には、大広間にいました」", "gives": []}))
good("a", "死ぬ前の三好の手紙", (T, "clues/-", {"id": "c-letter", "at": "sp-study", "text": "三好の書きかけの手紙。久我の借用書を、明日返すとある。", "gives": ["debt"]}))
good("a", "解けなくてもよい思い違いだと、書いてある", (T, "goal", ["killer"]), (T, "clues/0", None), (T, "clues/0", None), (T, "ends/0/needs", ["killer"]), (T, "handouts/1/wrong/0/stay", True))
good("a", "ステータスが8つちょうど", (T, "pieces/0/status", {"HP": 1, "MP": 1, "SAN": 1, "A": 1, "B": 1, "C": 1, "D": 1, "E": 1}))
good("a", "部屋の変数を使う", (T, "vars", {"強度": 3}), (T, "pieces/0/lines", ["1D100<={強度}*10 【嵐】"]))
good("a", "台詞に、数字とかっこが出てくる", (T, "pieces/0/lines", ["三人で行こう【小声】", "CC<={聞き耳} 【聞き耳】"]))
good("a", "別の版の書式", (T, "system", "Cthulhu"), (T, "pieces/0/lines", ["CCB<={SAN} 【正気度ロール】"]), (T, "clues/5/roll", {"skill": "図書館", "level": "hard"}))
good("a", "駒もハンドアウトも無い", (T, "pieces", []), (T, "handouts", []))
good("a", "話を聞ける時刻が、死ぬ前", (T, "start", "D1 18:50"), (T, "clues/1/who", "miyoshi"), (T, "clues/1/text", "「書斎の鍵は二本ある」"))

# ---- 作品 b：確かめる用
bad("b", "clue_stuck", "石のことは、水練に失敗すると分からない", (T, "clues/3/fail", None), (T, "clues/4", None))
bad("b", "clue_stuck", "艀へ行く「木箱の数」が、判定1つにかかっている", (T, "clues/0/roll", {"skill": "聞き込み", "target": 8}))
bad("b", "clue_never", "真壁に着く道が、両方とも切れている", (T, "clues/1", None), (T, "clues/1", None))
bad("b", "spot_closed", "倉は、開かない", (T, "spots/1/needs", ["sister"]), (T, "handouts/1/knows", []), (T, "handouts/1/secret", "あなたは、東雲に借りがある。"))
bad("b", "clue_single", "石のことを知る道が1つ", (T, "clues/3", None))
bad("b", "table_leak", "紹介文に、火をつけた人がいる", (T, "intro", "昨日、真壁が火をつけた七番艀が沈んだ。"))
bad("b", "table_leak", "駒のメモに、兄妹だと書いてある", (T, "pieces/2/memo", "港の食堂で働いている。真壁の妹。"))
bad("b", "table_leak", "HO1 の秘密に、箱の中身が書いてある", (T, "handouts/0/secret", "木箱は六つと聞いた。実は、中身は石だ。"))
bad("b", "table_leak", "読み上げに、箱の中身がある", (T, "spots/2/open", "水の底の箱には、石が詰まっている。"))
bad("b", "piece_open", "隠していない駒の台詞に、兄妹のことがある", (T, "pieces/2/lines", ["兄の真壁のことは、言わないで"]))
bad("b", "clue_silent", "石の手がかりなのに、石と書いていない", (T, "clues/3/text", "引き上げた箱は、ひどく重い。"))
bad("b", "clue_unaware", "東雲は、汽笛のことを知らない", (T, "clues/2/who", "shino"))
bad("b", "clue_dead", "煙に巻かれた梅津から話を聞く", (CLOCK, "events/-", {"id": "smoke", "time": "D1 23:00", "place": "pier", "who": ["ume"], "do": "梅津が倒れる", "dead": ["ume"]}))
bad("b", "number_conflict", "梅津の数が違う", (T, "clues/0/text", "「木箱なら四つだ。おれが数えた」"))
bad("b", "number_conflict", "読み上げの木箱の数が違う", (T, "spots/2/open", "水の底に、木箱が七つ並んでいる。"))
bad("b", "testimony_off", "梶は六時過ぎ、港務所にいた", (T, "clues/2/text", "「六時十五分には、桟橋にいたよ」"))
bad("b", "travel_short", "17:20 に倉、17:22 に桟橋。6分の道", (CLOCK, "events/-", {"id": "seen", "time": "D1 17:22", "place": "pier", "who": ["makabe"], "do": "真壁が桟橋を通る"}))
bad("b", "lie_closed", "真壁の嘘を崩す「汽笛」を、知る道が無い", (T, "clues/2", None), (T, "clues/5/needs", []))
bad("b", "wrong_stays", "HO1 の「六つ」が、解けない", (T, "clues/0", None), (T, "clues/3/needs", []), (T, "spots/2/needs", []))
bad("b", "end_closed", "兄妹が分かる道が無い", (T, "ends/0/needs", ["fire", "sister"]), (T, "handouts/1/knows", []), (T, "handouts/1/secret", "あなたは、東雲に借りがある。"))
bad("b", "end_none", "時間切れの結末が無い", (T, "ends/1", None))
bad("b", "label_missing", "駒に無い「操船」", (T, "pieces/0/lines", ["2D6+{操船} 【操船】"]))
bad("b", "label_twice", "変数と技能の名前が同じ", (T, "vars", {"観察": 3}))
bad("b", "skill_absent", "誰も「潜水」を持っていない", (T, "clues/3/roll/skill", "潜水"))
bad("b", "roll_format", "不等号が全角", (T, "pieces/0/lines", ["2D6+{観察}≧9 【観察】"]))
bad("b", "roll_target", "目標値の要る判定に、目標値が無い", (T, "clues/3/roll", {"skill": "水練"}))

good("b", "そのまま")
good("b", "六つと言うのは、思い違いのある HO1 だけ", (T, "handouts/0/secret", "書類では、木箱は六つになっている。"))
good("b", "木箱を一つだけ上げる", (T, "clues/3/text", "木箱を一つ引き上げる。中に、石が詰まっている。"))
good("b", "真壁が決めてある嘘を言う", (T, "clues/-", {"id": "k-say", "who": "makabe", "text": "「六時過ぎは、倉にいました」", "gives": []}))
good("b", "梶が、合っていることを言う", (T, "clues/2/text", "「六時十五分なら、港務所で茶を飲んでいた。汽笛は鳴っていない」"))
good("b", "東雲の話し方で、兄がいるとだけ言う", (T, "pieces/2/lines", ["兄がいます。もう、何年も会っていませんけど"]))
good("b", "百面のダイスを使う道具に変える", (T, "roll", "1D100<={v}"), (T, "clues/3/roll", {"skill": "水練"}), (T, "pieces/0/skills", {"水練": 40, "観察": 50}), (T, "pieces/0/lines", ["1D100<={観察} 【観察】"]))
good("b", "修正が負の数", (T, "pieces/0/skills/水練", -1))
good("b", "倒れたのは、話を聞いた後", (CLOCK, "events/-", {"id": "smoke", "time": "D2 11:00", "place": "pier", "who": ["ume"], "do": "梅津が倒れる", "dead": ["ume"]}))
good("b", "場所を持たない手がかり", (T, "clues/1/at", None))
good("b", "結末が3つ", (T, "ends/-", {"id": "e3", "name": "半分の答え", "needs": ["fire"], "text": "箱のことは、誰も訊かない。"}))
good("b", "決め台詞だけの駒", (T, "pieces/-", {"id": "q-kaji", "who": "kaji", "lines": ["油ならあるよ。一つ足りないがね"], "hide": True}))

if __name__ == "__main__":
    doc = dict(worlds=dict(a=A, b=B), cases=CASES)
    (Path(__file__).parent / "cases.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for w in "ab":
        print(w, "壊した", sum(c["world"] == w and bool(c["want"]) for c in CASES), "正しい", sum(c["world"] == w and not c["want"] for c in CASES))
