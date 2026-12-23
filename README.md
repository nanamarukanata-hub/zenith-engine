# ZENITH Engine

キャラクター中心の作品（小説・ゲームシナリオ・二次創作）のための、原作キャラ索引の検索と再現の道具。Spring Boot のローカルサービスと、Python 標準機能だけのクライアントでできている。

- **キャラに特化。** 索引の単位は場面ではなく人物。話者帰属つきの台詞をため、人物単位で検索し、声の実測とサンプルを返す。
- **索引は手元で作る。** このリポジトリに原作データ（実在作品の台詞・キャラ名・固有名詞）は入っていない。利用者が自分の資料から索引を構築し、自分のマシンで動かす。
- **再現には根拠を付ける。** 声の再現に使う台詞は、作品・場面・出所つきで取得する。サンプルに無い台詞は、推測として扱う。
- **同一キャラは作品をまたいで1件。** 続編や別媒体で名前や立場が変わっても、正規IDで束ねて管理する。

汎用の小説・台本の執筆支援（構成、改稿、整合性の検査）は姉妹プロジェクトの [ZENITH Novel](https://github.com/nanamarukanata-hub/zenith-novel) の領分で、こちらはキャラ索引に絞っている。両者は独立していて、片方だけでも使える。

*English: a character-first index and voice-reproduction tool for character-driven fiction. A local Spring Boot service holds a speaker-attributed line index that the user builds from their own materials — this repository ships no canon data. A stdlib-only Python client searches the index and fetches voice samples with citations.*

## 機能

| 機能 | 内容 |
|---|---|
| 索引の構築 | 台詞コーパス（JSONL）を起動時に読み込み、characterId で束ねる。壊れた行は数えて飛ばす |
| 台詞の検索 | 本文・話者名・場面への部分一致。作品・場面・話者で絞れる。`web=true` で RustXNG の外部検索を別枠に併記 |
| 声サンプルの取得 | 全台詞から機械的に数えた実測プロファイル（文長、！？…の率、語尾、一人称）と、出所つきサンプル |
| 複数作品の同一キャラ管理 | characterId が正規の束ね役。作品ごとの表示名と登場作品を保持する |

## 起動

サーバーには JDK 17 以上と Maven が要る。

```sh
cd server
# 自分のコーパスを corpus/ に置く（無ければ収録の demo.jsonl が読まれる。全て架空の見本）
mvn spring-boot:run
# → http://127.0.0.1:18081
```

クライアントは Python 3.10 以上、追加導入なし。

```sh
python3 client/zenith_engine.py status                  # 稼働と索引の規模
python3 client/zenith_engine.py characters              # キャラ一覧
python3 client/zenith_engine.py search 灯台 --character minato
python3 client/zenith_engine.py search 霧 --web         # RustXNG の結果を別枠に
python3 client/zenith_engine.py voice minato            # 声プロファイル＋サンプル＋引用
```

接続先は `--base-url` または環境変数 `ZENITH_ENGINE_URL` で変えられる。

## 索引の作り方

`server/corpus/` に置いた `*.jsonl` が全部読まれる。1行が台詞1件。

| 項目 | 意味 |
|---|---|
| `characterId` | 複数作品にまたがる同一キャラの正規ID。省略すると `character` がIDになる |
| `character` | その作品での表示名 |
| `work` | 作品の識別名（自分の付けるラベル） |
| `scene` | 場面の識別名 |
| `source` | 出所のメモ（巻、ファイル名など、手元の記録） |
| `text` | 台詞の本文 |

```json
{"characterId": "minato", "character": "ミナト", "work": "霧凪島の灯台", "scene": "第1場 灯台の朝", "source": "demo.jsonl", "text": "俺はこの灯台で生まれたんだ"}
```

（この例は収録見本の架空キャラ。実在作品の台詞をこのリポジトリへ追加しないこと。索引は各自の手元に置く。）

設定は環境変数で差し替える：`ZENITH_ENGINE_PORT`（既定 18081）、`ZENITH_ENGINE_CORPUS`（既定 `./corpus`）、`RUSTXNG_URL`（既定 `http://127.0.0.1:29483`）、`RUSTXNG_ENABLED`。

## 再現の作法

- 声の基準は、取得したサンプルと実測プロファイルに置く。一人称、呼称、語尾、文の長さ、感嘆の率、温度感の幅。
- サンプルがある人物は、その署名の範囲で書く。原作に無い場面でも、署名を保って状況だけを新しくする。
- サンプルが無い人物・場面の声は推測になる。推測だと分かるように記し、署名の断定をしない。
- RustXNG など外部検索の結果は参考情報で、再現の根拠にはしない。根拠は索引から取得した台詞だけに置く。

この作法は [ZENITH Novel の `crossover.md`](https://github.com/nanamarukanata-hub/zenith-novel/blob/main/skills/zenith-novel/references/crossover.md)（声の外挿規律）と対になっている。

## API

| メソッドとパス | 内容 |
|---|---|
| `GET /api/health` | 稼働、キャラ数、台詞数、読み飛ばした行数、RustXNG の接続先 |
| `GET /api/characters` | キャラ一覧（正規ID、作品ごとの表示名、登場作品、台詞数） |
| `GET /api/characters/{characterId}/voice?work=&scene=&limit=` | 実測プロファイルとサンプル |
| `GET /api/search?q=&character=&work=&scene=&limit=&web=` | 台詞検索。`web=true` で RustXNG の結果を別枠に |

## 開発と検証の状態

```sh
python3 -m unittest discover -s tests   # クライアントのテスト（スタブサーバー相手）
```

- GitHub Actions のワークフロー（Python クライアントのテストのみ、Java 側は対象外）は用意したが、push に使うトークンに `workflow` スコープが無いため、まだリポジトリに入っていない。ファイルは手元にあり、権限のある方法で追加すればそのまま動く。当面の検証はローカルの単体テストで行う。
- **この 0.1.0 の Java ソースは、JDK の無い環境で作成したためコンパイル未検証**である。ソースと設定（pom.xml／application.yml／クラス間の参照）の整合確認までは行ったが、初回起動は手元の JDK で確かめてほしい。不具合があれば Issue へ。
- 設計の判断は [`docs/DESIGN.md`](docs/DESIGN.md)、変更点は [`CHANGELOG.md`](CHANGELOG.md)。

MIT License。
