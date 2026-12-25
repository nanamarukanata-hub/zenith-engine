; 人が手で書いた形。日本語のラベル、[l][r]、マクロ、[if] の中の選択肢、[link]、[call] を混ぜてある。
*start|終点の駅
[cm]
[clearfix]
[title name="終点の駅"]
[position layer="message0" left=160 top=500 width=1000 height=200 page=fore visible=true]
[ptext name="chara_name_area" layer="message0" color="white" size=28 bold=true x=180 y=510]
[chara_config ptext="chara_name_area"]
@layopt layer=message0 visible=true
[eval exp="f.切符 = false; f.count = 0"]
[macro name="lr"]
[l][r]
[endmacro]
[macro name="駅員"]
[chara_ptext name="ekiin" face="%face|normal"]
[endmacro]
[chara_new name="ekiin" storage="chara/ekiin.png" jname="駅員"]
[chara_face name="ekiin" face="smile" storage="chara/ekiin_s.png"]
[chara_face name="ekiin" face="normal" storage="chara/ekiin.png"]
[chara_new name="tabi" storage="chara/tabi.png" jname="旅人"]
[chara_face name="tabi" face="困り" storage="chara/tabi_k.png"]

#
電車は、もう動かない。[lr]
ホームの灯が、[ruby text="ひと"]一つだけ残っている。[p]

[駅員 face="smile"]
「お客さん、[font size=40]終点[resetfont]ですよ」[p]
#tabi:困り
「\[乗り過ごし\]、ですか」[l][r]
「次は」[p]
#駅員
「始発まで、六時間」[p]

*待合室|待合室
[cm]
#
どうしますか。
[glink text="切符を探す" target="*切符" cond="!f.切符" x=300 y=100]
[if exp="f.切符 && f.count >= 1"]
[glink text="切符を見せる" target="*出口" exp="f.count += 1" x=300 y=200]
[else]
[glink text="ベンチで待つ" storage="station.ks" target="*bench" x=300 y=200]
[endif]
[s]

*切符
[cm]
@eval exp="f.切符 = true, f.count++"
#旅人
_  ポケットの底に、あった。[p]
[jump target="*待合室"]

*bench
[if exp="f.count == 0"]
#
ベンチは、[l]冷たい。[p]
[elsif exp="f.count > 1"]
二度は来ない。[p]
[else]
ベンチは、少し温かい。[p]
[endif]
/*
  [jump target="*消した場面"]
*/
#
[link target="*出口"]【１】外へ出る[endlink][r]
[link target="*待合室"]【２】戻る[endlink][r]
[s]

*出口
[cm]
[jump target="*朝" cond="f.count >= 2"]
【駅員】「切符が、まだですよ」[p]
[jump target="*待合室"]

*朝
@bg storage="morning.jpg" time=1000
#駅員
「お気をつけて」[p]
[jump storage="title.ks"]
