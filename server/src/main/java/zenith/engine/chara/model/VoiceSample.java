package zenith.engine.chara.model;

/** 再現の根拠として返す台詞サンプル。出所（work／scene／source）を必ず伴う。 */
public record VoiceSample(String character, String work, String scene, String source, String text) {
}
