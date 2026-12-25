// 門番の場面
VAR coins = 2
VAR has_key = false
-> gate

=== gate ===
/* 複数行の
   覚え書き */
番兵がこちらを見た。 # 表情:渋い
番兵: 何の用だ。
* (greet) [挨拶する]
    あなた: こんばんは。
* (rush) 「どいてくれ[。」]」あなたは言った。
    番兵: 礼を知らんのか。
- 番兵は鼻を鳴らした。
* {greet} [世間話をする] 冷えますね、と言ってみる。
    番兵は少し笑った。
* {not greet} [黙っている]
+ {coins >= 2} [金を渡す]
    ~ coins -= 2
    ~ has_key = true
    番兵は鍵を差し出した。 -> inside
- (after) 風が吹いた。
{
- coins > 1: 財布はまだ重い。
- coins == 1:
    財布は軽い。
- else: 財布は空だ。
}
-> market.stall

=== market ===
= stall
市場に出た。
* [林檎を買う]
    ~ coins = coins - 1
    -> stall
* [魚を見る]
    魚は濁った目をしていた。
    ** [つつく]
        店主: 触るな！
        *** [謝る]
            店主: まあいい。
        *** [逃げる] -> alley
        --- 店主は背を向けた。
    ** [離れる]
    -- 潮のにおいが残った。
    -> stall
* -> alley
= hidden
誰も来ない。
-> END

=== alley ===
{ coins:
- 0: 一文無しだ。
- 1: 一枚だけ残った。
- else: まだ買える。
}
{has_key: 鍵が鳴る。|手ぶらだ。}
{ gate.rush:
    番兵の声が、まだ耳に残っている。
}
{ has_key:
    + [扉を開ける] -> inside
}
+ [帰る] -> END

=== inside ===
中は暗い。
-> END
