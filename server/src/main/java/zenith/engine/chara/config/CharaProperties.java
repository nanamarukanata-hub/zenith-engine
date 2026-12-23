package zenith.engine.chara.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * サービス設定。接続先とコーパスの置き場所は環境変数で差し替えられる
 * （application.yml を参照）。秘密情報は扱わない。
 */
@ConfigurationProperties(prefix = "chara")
public record CharaProperties(String corpusDir, Rustxng rustxng) {

    public record Rustxng(String baseUrl, boolean enabled, int timeoutSeconds) {
    }

    public CharaProperties {
        if (corpusDir == null || corpusDir.isBlank()) {
            corpusDir = "./corpus";
        }
        if (rustxng == null) {
            rustxng = new Rustxng("http://127.0.0.1:29483", true, 5);
        }
    }
}
