package zenith.engine.chara.model;

/** 索引検索のヒット。話者帰属（characterId／character）と場面・出所を伴う。 */
public record SearchHit(String characterId, String character, String work, String scene, String source,
                        String text, int score) {
}
