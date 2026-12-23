package zenith.engine.chara.model;

import java.util.List;

/** キャラ1件の要約。names は作品ごとの表示名、works は登場作品のラベル。 */
public record CharacterSummary(String characterId, List<String> names, List<String> works, int lines) {
}
