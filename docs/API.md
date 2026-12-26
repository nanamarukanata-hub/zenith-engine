# 手元のサーバー

`zenith serve` で起動する。作品フォルダの中なら、その作品の台詞集（`lines/`）と原作資料（`lore/`）を、外なら `--corpus` のフォルダにある `.jsonl` を読む。ファイルが変われば、次の要求で読み直す。

- 待つのは `127.0.0.1` だけ。よそのサイトのページから来た要求は断る。
- 読むだけ。作品も台詞集も書き換えない。
- 返事は JSON。誤りは `{"error": "理由"}` と、400（書き方）・403（この端末の外）・404（無い）・405（呼び方）。
- 作品の中では、`zenith.json` の `clocks` に書いた時点より先の台詞は出さない。

| 設定 | 既定 |
|---|---|
| `--port`、`ZENITH_ENGINE_PORT` | 18081 |
| `--corpus`、`ZENITH_ENGINE_CORPUS` | `./corpus` |
| `RUSTXNG_URL` | `http://127.0.0.1:29483`（SearXNG と同じ形の検索） |
| `RUSTXNG_ENABLED` | `true` |

## 0.1.0 からある物

| 呼び方 | 返す物 |
|---|---|
| `GET /api/health` | 稼働、人数、行数、飛ばした行、台詞集の場所、RustXNG の設定 |
| `GET /api/characters` | 人物ごとの ID・名前・作品・行数 |
| `GET /api/search?q=&character=&work=&scene=&limit=&web=` | `hits`（台詞）。`web=true` なら、外の検索結果を `web` に別枠で返す。外の結果は根拠にしない |
| `GET /api/characters/{id}/voice?work=&scene=&limit=` | 全部の台詞から数えた `profile` と、絞り込んだ `samples` |

## 1.0.0 で足した物

`who` は何度でも書ける。

| 呼び方 | 返す物 |
|---|---|
| `GET /api/voice/pack?who=&scene=&mood=&count=` | 数えた話し方と、場面に近い実際の台詞。書く役へそのまま渡せる文章（`text`） |
| `POST /api/voice/match` `{"text": "…"}` | 書いた台詞の、一人称・呼び方・口調のずれと丸写し |
| `GET /api/lore/pack?who=&pov=&scene=&count=` | 場面の時点で使える原作の設定（`text`）。作品フォルダで起動した時だけ |
| `GET /api/lore/search?q=&limit=` | 原作資料を言葉で引く。先の出来事も返すので、書く役には見せない |
| `POST /api/lore/check` `{"text": "…", "who": ["…"], "pov": "…"}` | 原作の時点・呼び方・知識・力との食い違い |

送る時は `Content-Type: application/json`。
