package zenith.engine.chara.model;

import java.util.List;

/** 検索の応答。hits は索引から、web は RustXNG から（web=true の時だけ）。note に両者の格の違いを書く。 */
public record SearchResponse(String query, List<SearchHit> hits, List<WebHit> web, String note) {
}
