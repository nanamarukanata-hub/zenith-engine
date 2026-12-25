# Changelog

## 1.0.0（準備中）

## 0.1.0

- ZENITH Engine の初回公開。キャラクター中心の作品に特化した単体プロジェクトとして、ZENITH Novel からキャラ索引の方向だけを切り出して新設した（コードとデータの共有はない）。
- Spring Boot サービス（`server/`）：台詞コーパス（JSONL）からキャラ索引を構築し、`characterId` で複数作品にまたがる同一キャラを束ねる。API は `/api/health`、`/api/characters`、`/api/characters/{id}/voice`、`/api/search`。
- 声プロファイルは機械的な数え上げのみ（文長、！？…の率、語尾、一人称）。サンプルは作品・場面・出所つきで返し、再現の根拠を取得台詞に限定する作法を README に明記した。
- 検索は `web=true` で RustXNG（SearXNG 互換、接続先は設定可能・既定はローカル）の結果を別枠に併記できる。外部検索は根拠ではなく参考として区別する。
- Python クライアント（`client/zenith_engine.py`）：標準機能のみ。`status`／`characters`／`search`／`voice`。`voice` は引用と推測の線引きを付け足す。
- 収録見本（`server/corpus/demo.jsonl`）は全て架空のキャラと台詞。実在作品のデータは含まない。
- 検証の範囲：Python クライアントの単体テスト7件（スタブサーバー相手）全合格。Java 側は JDK の無い環境で作成したためコンパイル未検証で、ソースと設定の整合確認まで。GitHub Actions のワークフローは用意したが、push トークンの `workflow` スコープ不足で未収録（手元にファイルあり）。
