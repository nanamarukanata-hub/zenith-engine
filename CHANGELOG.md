# Changelog

## Unreleased

- 設定検索の全件走査・全件ソートを削減し、索引の重複保持を解消。標準辞書の活用形を再利用。
- 確認票の欠落・無効な引用・重複ID・別場面の混入を検出し、ディレクトリを示すIDを拒否。
- 再現可能な性能ベンチと [Blood採用評価](docs/BLOOD-EVALUATION.md) を追加。

- 確定・設定採用で例外が出た場合に、関連ファイルの変更を復元する。
- 現在の分岐で有効でない場面への取り消しを拒否する。
- RP巻き戻し後も設定提案に安定した別IDを割り当てる。
- 故障注入を含む回帰テストと [強化計画](docs/ROADMAP.md) を追加。

## 1.0.0

キャラ索引の道具から、物語エンジンへ作り直した。Java のサーバーは外し、Python の標準ライブラリだけで動く。

- 導入先：Claude Code、Codex、Hermes Agent、Gemini CLI、OpenCode、`npx skills add`。
- 作品の記憶：人物、事実、秘密、伏線、分岐、時点。確定は作者の承認だけで行い、記録は鎖でつなぐ。
- 筋：`zenith plot` が案を6つ出させ、読まれる案とつぶれる案を、本文の前に落とす。
- 執筆：設計・執筆・推敲・確認・初読の役ごとの票。`zenith next`、`take`、`run`。
- 検査：視点、秘密、知識、呼び方、数、時間割と証言、章の構成、話をまたぐ癖、誤字脱字の確認。
- 声：台詞集から話し方を数え、場面に近い見本を出し、書いた台詞と突き合わせる。
- 辻褄：原作の表を読み込み、時点の先の出来事や、知らないはずの知識を見つける。
- `zenith humanize`：AI らしい型だけを直す。台詞、名前、数、終わり方は変えない。
- `zenith manga`：小説の本文から漫画のネーム。OMNY と HTML で書き出す。
- `zenith rp`：なりきりの記録、返事の検査、巻き戻し、Character Card V2・V3 の読み書き。
- `zenith trpg`：進行資料、配る紙、ココフォリアの駒、BCDice の判定。
- `zenith publish`：縦書きの EPUB 3 と通し原稿。
- 年齢の区分と、外せない関門。
- 0.1.0 から移る人へ：`client/zenith_engine.py` は、`zenith serve` を相手にそのまま動く。台詞集の `.jsonl` は `corpus/` に置く。

## 0.1.0

- ZENITH Engine の初回公開。キャラクター中心の作品に特化した単体プロジェクトとして、ZENITH Novel からキャラ索引の方向だけを切り出して新設した（コードとデータの共有はない）。
- Spring Boot サービス（`server/`）：台詞コーパス（JSONL）からキャラ索引を構築し、`characterId` で複数作品にまたがる同一キャラを束ねる。API は `/api/health`、`/api/characters`、`/api/characters/{id}/voice`、`/api/search`。
- 声プロファイルは機械的な数え上げのみ（文長、！？…の率、語尾、一人称）。サンプルは作品・場面・出所つきで返し、再現の根拠を取得台詞に限定する作法を README に明記した。
- 検索は `web=true` で RustXNG（SearXNG 互換、接続先は設定可能・既定はローカル）の結果を別枠に併記できる。外部検索は根拠ではなく参考として区別する。
- Python クライアント（`client/zenith_engine.py`）：標準機能のみ。`status`／`characters`／`search`／`voice`。`voice` は引用と推測の線引きを付け足す。
- 収録見本（`server/corpus/demo.jsonl`）は全て架空のキャラと台詞。実在作品のデータは含まない。
- 検証の範囲：Python クライアントの単体テスト7件（スタブサーバー相手）全合格。Java 側は JDK の無い環境で作成したためコンパイル未検証で、ソースと設定の整合確認まで。GitHub Actions のワークフローは用意したが、push トークンの `workflow` スコープ不足で未収録（手元にファイルあり）。
