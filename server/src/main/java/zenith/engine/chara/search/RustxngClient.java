package zenith.engine.chara.search;

import com.fasterxml.jackson.databind.JsonNode;
import java.net.URI;
import java.util.ArrayList;
import java.util.List;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.util.UriComponentsBuilder;
import zenith.engine.chara.config.CharaProperties;
import zenith.engine.chara.model.WebHit;

/**
 * 利用者のローカル検索基盤（RustXNG）への接続。SearXNG 互換の
 * GET /search?q=...&format=json を想定する。接続先は設定で差し替え可能。
 * 失敗しても索引検索は止めない（空を返し、呼び出し側が区別して表示する）。
 */
@Component
public class RustxngClient {

    private final CharaProperties.Rustxng config;
    private final RestClient client;

    public RustxngClient(CharaProperties properties) {
        this.config = properties.rustxng();
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        int ms = Math.max(1, config.timeoutSeconds()) * 1000;
        factory.setConnectTimeout(ms);
        factory.setReadTimeout(ms);
        this.client = RestClient.builder().requestFactory(factory).build();
    }

    public boolean enabled() {
        return config.enabled();
    }

    public String baseUrl() {
        return config.baseUrl();
    }

    public List<WebHit> search(String query, int limit) {
        if (!config.enabled()) {
            return List.of();
        }
        try {
            URI uri = UriComponentsBuilder.fromHttpUrl(config.baseUrl() + "/search")
                    .queryParam("q", query)
                    .queryParam("format", "json")
                    .build()
                    .toUri();
            JsonNode root = client.get().uri(uri).retrieve().body(JsonNode.class);
            List<WebHit> hits = new ArrayList<>();
            if (root != null && root.has("results") && root.get("results").isArray()) {
                for (JsonNode row : root.get("results")) {
                    if (hits.size() >= limit) {
                        break;
                    }
                    hits.add(new WebHit(text(row, "title"), text(row, "url"), text(row, "content")));
                }
            }
            return hits;
        } catch (Exception e) {
            return List.of();
        }
    }

    private static String text(JsonNode node, String field) {
        JsonNode value = node.get(field);
        return value == null || value.isNull() ? "" : value.asText();
    }
}
