# ZENITH Engine

日本語の小説・ラノベ・なりきり（RP）のための物語エンジン。作品まるごとの記憶を持ち、書く前に筋を選び、書いた後に食い違いを探す。漫画のネームと卓上ゲーム（TRPG）のシナリオも、同じ設定から作れる。

- **本文を書くのは、あなたの AI。** エンジンは、書く役に渡す票と、稿の検査を受け持つ。
- **Python 3.10 以上だけで動く。** API キーも、`pip install` も要らない。Python が無い環境でも、書き方の資料は使える。
- **原作のデータは入っていない。** 台詞集や設定資料は、手元の物から自分で作る。

*English: a Japanese-first story engine. It keeps a whole work's canon, secrets and timeline, helps pick a plot before writing, and checks every draft. It also makes manga storyboards, tabletop scenarios and character roleplay from the same canon. Python standard library only. Your own AI writes the prose.*

## 導入

| 使う物 | 手順 |
|---|---|
| Claude Code | `/plugin marketplace add nanamarukanata-hub/zenith-engine` → `/plugin install zenith-engine@zenith-engine` |
| Codex | `codex plugin marketplace add nanamarukanata-hub/zenith-engine` → `codex plugin add zenith-engine@zenith-engine` |
| Hermes Agent | `hermes plugins install nanamarukanata-hub/zenith-engine` → `hermes plugins enable zenith-engine` |
| Gemini CLI | `gemini extensions install https://github.com/nanamarukanata-hub/zenith-engine` |
| OpenCode ほか | `npx skills add nanamarukanata-hub/zenith-engine` |
| 単体 | このリポジトリを置いて `python3 skills/zenith-engine/scripts/zenith.py --help` |

## 使い方

普通に頼めばよい。

> 終電に乗り遅れた高校生が、忘れ物係の死神に会う話。ラノベで1話。
>
> 第7話の続き。来栖の秘密は、まだ読者にも伏せて。
>
> 昭和の灯台守の話を書きたい。仕事の中身を、ちゃんと調べてから。
>
> この章、AIっぽいから直して。台詞は変えないで。
>
> この場面を漫画のネームにして。4ページで。

コマンドでも使える。下の `zenith` は `python3 skills/zenith-engine/scripts/zenith.py` の略。Windows では `python3` を `py` と打つ（`mcp.json` の `command` も同じ）。

| したいこと | コマンド |
|---|---|
| 作品を作り、書く・確かめる・直すを順に進める | `zenith new` → `zenith next` → `zenith take` → `zenith accept` |
| 筋の案を6つ出し、先の読める案と、つぶれる案を落とす | `zenith plot 依頼.txt --out 筋/` |
| 稿を検査する（作品が無くてもよい） | `zenith check --file 稿.txt` |
| 台詞から話し方を数え、場面に近い見本を出す | `zenith voice gather` → `zenith voice pack` |
| 原作の時点・呼び方・知識との食い違いを見る | `zenith lore gather` → `zenith lore check` |
| 現実の仕事や時代を取材する。原文を残し、引用が原文にあるかを確かめ、場面に近い分だけを書く票へ載せる | `zenith dig new` → `get` → `ask` → `keep` |
| 移動時間と証言の食い違いを見る | `zenith alibi` |
| 漫画のネーム（OMNY と、見開きで見る HTML） | `zenith manga 本文.txt` |
| なりきり。長い記憶、くり返しの防止、巻き戻し、キャラクターカード | `zenith rp new` → `turn` → `keep` |
| TRPG の進行資料、ココフォリアの駒、BCDice の判定 | `zenith trpg new` → `check` → `out` |
| 縦書きの EPUB | `zenith publish epub` |
| ほかのアプリから使う | `zenith serve`（[API](docs/API.md)）、`zenith mcp` |

確定、設定の変更、取り消しは、作者が承認した時だけ行う。設定まで入った見本が [`examples/lost-property`](examples/lost-property/) にある。

## 測った数字

| 測った物 | 結果 |
|---|---|
| 台詞10行から、4人の誰かを当てる（公有の戯曲8作。調整に使っていない） | 78.3%（0.1.0 の数え方では 57.0%） |
| 原作との食い違い7種（検査用に作った架空の資料、21件。調整に使っていない） | 19件を検出 |
| 　同：公有の小説3作の自然な本文 | 24/40 |
| RP の重大な違反（検査用に作った25件。調整に使っていない）／正しい返事での誤報 | 25件を検出／22件中1件 |
| RP を300回続けた後、昔の出来事を次の票に呼び戻す（160回。調整に使っていない） | 返事に1行の要約が付けば 100%、付かなくても 89%（1.0.0 では 68%） |
| RP の返事に仕込んだ言い回しのくり返し300か所／人の小説150本での誤報 | 300か所を検出／3本 |
| 500話の作品で、次の一手を出すまで | 0.34秒（1.0.0 では 2.54秒） |
| 漫画のネーム200本の重なり・はみ出し／OMNY の公式の検査 | 0／誤り0・警告0 |
| TRPG の判定の書式を BCDice に通す（105行） | 食い違い0 |

測り直す道具は [`evals/`](evals/) にある。

## 年齢の区分

作品は全年齢が既定で、R15 と成人向けを選べる。成人向けだけを手元のモデルへ回す設定もある（[書き方](skills/zenith-engine/references/rp.md)）。性的な場面は、出る人物の全員を設定で18歳以上と確認できる時だけ通す。未成年、年齢の分からない人物、実在の人物は止まり、この決まりは外せない。どこまで書けるかは、使うモデルの規約による。モデルの制限を外す指示は入れていない。

## 開発

```sh
python3 -m unittest discover -s tests
python3 evals/bench/run.py
```

設計は [`docs/DESIGN.md`](docs/DESIGN.md)、判断の理由は [`docs/DECISIONS.md`](docs/DECISIONS.md)、変更点は [`CHANGELOG.md`](CHANGELOG.md)。実在作品の台詞や設定資料を、このリポジトリへ足さない。

MIT License。
