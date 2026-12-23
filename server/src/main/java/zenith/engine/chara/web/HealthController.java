package zenith.engine.chara.web;

import java.util.LinkedHashMap;
import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import zenith.engine.chara.corpus.CharacterIndex;
import zenith.engine.chara.corpus.CorpusLoader;
import zenith.engine.chara.search.RustxngClient;

/** 稼働状態と索引の規模を返す。クライアントの `status` はここを見る。 */
@RestController
@RequestMapping("/api")
public class HealthController {

    private final CorpusLoader loader;
    private final CharacterIndex index;
    private final RustxngClient rustxng;

    public HealthController(CorpusLoader loader, CharacterIndex index, RustxngClient rustxng) {
        this.loader = loader;
        this.index = index;
        this.rustxng = rustxng;
    }

    @GetMapping("/health")
    public Map<String, Object> health() {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("status", "ok");
        body.put("characters", index.summaries().size());
        body.put("lines", loader.entries().size());
        body.put("skippedLines", loader.skipped());
        body.put("corpusDir", loader.corpusDir());
        body.put("rustxngBaseUrl", rustxng.baseUrl());
        body.put("rustxngEnabled", rustxng.enabled());
        return body;
    }
}
