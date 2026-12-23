package zenith.engine.chara.web;

import java.util.List;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import zenith.engine.chara.corpus.CharacterIndex;
import zenith.engine.chara.model.SearchHit;
import zenith.engine.chara.model.SearchResponse;
import zenith.engine.chara.model.WebHit;
import zenith.engine.chara.search.RustxngClient;

/**
 * 話者帰属つき台詞の検索。web=true の時だけ RustXNG の結果を別枠で併記する。
 * 外部検索の結果は索引の根拠ではないので、混ぜずに note で区別を明示する。
 */
@RestController
@RequestMapping("/api")
public class SearchController {

    private final CharacterIndex index;
    private final RustxngClient rustxng;

    public SearchController(CharacterIndex index, RustxngClient rustxng) {
        this.index = index;
        this.rustxng = rustxng;
    }

    @GetMapping("/search")
    public SearchResponse search(@RequestParam String q,
                                 @RequestParam(required = false) String character,
                                 @RequestParam(required = false) String work,
                                 @RequestParam(required = false) String scene,
                                 @RequestParam(defaultValue = "20") int limit,
                                 @RequestParam(defaultValue = "false") boolean web) {
        List<SearchHit> hits = index.search(q, character, work, scene, limit);
        List<WebHit> webHits = web ? rustxng.search(q, limit) : List.of();
        String note = web
                ? "web は RustXNG 経由の外部検索結果であり、索引の根拠ではない。再現の根拠は hits の取得台詞に置く。"
                : "索引内の検索のみ。外部検索は web=true で別枠に付く。";
        return new SearchResponse(q, hits, webHits, note);
    }
}
