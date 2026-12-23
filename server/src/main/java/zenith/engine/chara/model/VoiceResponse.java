package zenith.engine.chara.model;

import java.util.List;

/**
 * 声サンプル取得の応答。profile はそのキャラの全台詞から数え、
 * samples は条件で絞った取得分。basis には根拠の置き方を明記する。
 */
public record VoiceResponse(String characterId, List<String> names, List<String> works, VoiceProfile profile,
                            List<VoiceSample> samples, String basis) {
}
