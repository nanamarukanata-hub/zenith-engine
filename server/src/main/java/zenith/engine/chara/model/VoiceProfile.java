package zenith.engine.chara.model;

import java.util.List;

/**
 * 声の実測プロファイル。印象ではなく、索引の全台詞を機械的に数えた値だけを返す。
 * endings は語尾の頻出、pronouns は一人称候補を含む台詞数。
 */
public record VoiceProfile(int lines, double averageChars, double exclamationRate, double questionRate,
                           double ellipsisRate, List<EndingStat> endings, List<PronounStat> pronouns) {

    public record EndingStat(String ending, int count) {
    }

    public record PronounStat(String pronoun, int lines) {
    }
}
