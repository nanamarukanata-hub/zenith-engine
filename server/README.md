# ZENITH Engine — chara-index server

Spring Boot 3.3 / Java 17 のローカルサービス。利用者が手元で用意した台詞コーパスからキャラ索引を構築し、検索 API と声サンプル取得 API を提供する。

## 起動

```sh
mvn spring-boot:run          # 開発時
mvn package -DskipTests      # jar を作る場合
java -jar target/zenith-engine-chara-index-0.1.0.jar
```

既定のポートは 18081。コーパスは `./corpus` の `*.jsonl`（形式はルートの README「索引の作り方」）。収録の `corpus/demo.jsonl` は全て架空の見本で、差し替えて使う。

## 設定（環境変数）

| 変数 | 既定 | 意味 |
|---|---|---|
| `ZENITH_ENGINE_PORT` | `18081` | 待ち受けポート |
| `ZENITH_ENGINE_CORPUS` | `./corpus` | コーパスのフォルダ |
| `RUSTXNG_URL` | `http://127.0.0.1:29483` | RustXNG（利用者のローカル検索基盤）の接続先 |
| `RUSTXNG_ENABLED` | `true` | 外部検索の併記を使うか |

RustXNG へは SearXNG 互換の `GET /search?q=...&format=json` で問い合わせる。落ちていても索引検索は動き、外部分だけ空になる。

## 構成

| パッケージ | 役割 |
|---|---|
| `zenith.engine.chara` | 起動クラス |
| `config` | 設定（`chara.*`） |
| `model` | 索引の行と API の応答の型 |
| `corpus` | JSONL の読み込みと、characterId で束ねた索引・検索・声プロファイル |
| `search` | RustXNG クライアント（失敗しても空を返す） |
| `web` | REST コントローラ（`/api/health`、`/api/characters`、`/api/search`） |

注意：この版のソースは JDK の無い環境で作成され、コンパイル未検証である。初回は `mvn spring-boot:run` で起動を確認すること。
