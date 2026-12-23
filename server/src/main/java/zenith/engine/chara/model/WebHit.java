package zenith.engine.chara.model;

/** RustXNG 経由の外部検索のヒット。索引の根拠ではなく、参考情報として区別して返す。 */
public record WebHit(String title, String url, String content) {
}
