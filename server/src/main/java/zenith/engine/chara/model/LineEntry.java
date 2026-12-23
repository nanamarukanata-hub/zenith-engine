package zenith.engine.chara.model;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;

/**
 * 索引の1行＝台詞1件。利用者が手元のコーパス（JSONL）で用意する。
 *
 * @param characterId 複数作品にまたがる同一キャラを束ねる正規ID。省略時は character がそのままIDになる
 * @param character   その作品での表示名・呼称
 * @param work        作品の識別名（利用者が付けるラベル）
 * @param scene       場面の識別名（利用者が付けるラベル）
 * @param source      出所のメモ（巻・ファイル名など。利用者の手元の記録）
 * @param text        台詞の本文
 */
@JsonIgnoreProperties(ignoreUnknown = true)
public record LineEntry(String characterId, String character, String work, String scene, String source,
                        String text) {

    /** 正規ID。characterId が無ければ表示名で代用する。 */
    public String id() {
        return characterId == null || characterId.isBlank() ? character : characterId;
    }
}
