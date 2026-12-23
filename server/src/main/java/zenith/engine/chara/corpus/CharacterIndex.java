package zenith.engine.chara.corpus;

import jakarta.annotation.PostConstruct;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.springframework.stereotype.Component;
import zenith.engine.chara.model.CharacterSummary;
import zenith.engine.chara.model.LineEntry;
import zenith.engine.chara.model.SearchHit;
import zenith.engine.chara.model.VoiceProfile;
import zenith.engine.chara.model.VoiceResponse;
import zenith.engine.chara.model.VoiceSample;

/**
 * characterId で束ねた索引。同一キャラが複数作品に出る場合は、
 * 作品ごとの表示名を保持したまま1件として管理する。
 * 検索は部分一致の単純なスコア付け（本文＞話者名＞場面）で、順位は決定的に返す。
 */
@Component
public class CharacterIndex {

    private static final List<String> PRONOUN_CANDIDATES =
            List.of("私", "僕", "俺", "あたし", "わたし", "わたくし", "自分");
    private static final String TRAILING = "。」』）！？…、";
    private static final int MAX_LIMIT = 200;

    private final CorpusLoader loader;
    private final Map<String, List<LineEntry>> byId = new LinkedHashMap<>();

    public CharacterIndex(CorpusLoader loader) {
        this.loader = loader;
    }

    @PostConstruct
    public void build() {
        for (LineEntry entry : loader.entries()) {
            byId.computeIfAbsent(entry.id(), k -> new ArrayList<>()).add(entry);
        }
    }

    public List<CharacterSummary> summaries() {
        List<CharacterSummary> rows = new ArrayList<>();
        for (Map.Entry<String, List<LineEntry>> e : byId.entrySet()) {
            rows.add(new CharacterSummary(e.getKey(), names(e.getValue()), works(e.getValue()),
                    e.getValue().size()));
        }
        return rows;
    }

    public boolean contains(String characterId) {
        return byId.containsKey(characterId);
    }

    public VoiceResponse voice(String characterId, String work, String scene, int limit) {
        List<LineEntry> all = byId.getOrDefault(characterId, List.of());
        List<VoiceSample> samples = all.stream()
                .filter(e -> work == null || work.equals(e.work()))
                .filter(e -> scene == null || (e.scene() != null && e.scene().contains(scene)))
                .limit(clamp(limit))
                .map(e -> new VoiceSample(e.character(), e.work(), e.scene(), e.source(), e.text()))
                .toList();
        String basis = "profile は全 " + all.size() + " 件の台詞から機械的に数えた値。"
                + "再現の根拠は samples の取得台詞に置くこと。サンプルに無い場面・相手・感情の台詞は推測として扱う。";
        return new VoiceResponse(characterId, names(all), works(all), profile(all), samples, basis);
    }

    public List<SearchHit> search(String query, String character, String work, String scene, int limit) {
        List<SearchHit> hits = new ArrayList<>();
        for (LineEntry e : loader.entries()) {
            if (character != null && !character.equals(e.id()) && !character.equals(e.character())) {
                continue;
            }
            if (work != null && !work.equals(e.work())) {
                continue;
            }
            if (scene != null && (e.scene() == null || !e.scene().contains(scene))) {
                continue;
            }
            int score = occurrences(e.text(), query) * 3
                    + (e.character() != null && e.character().contains(query) ? 2 : 0)
                    + (e.scene() != null && e.scene().contains(query) ? 1 : 0);
            if (score > 0) {
                hits.add(new SearchHit(e.id(), e.character(), e.work(), e.scene(), e.source(), e.text(), score));
            }
        }
        hits.sort(Comparator.comparingInt(SearchHit::score).reversed());
        return hits.stream().limit(clamp(limit)).toList();
    }

    private static VoiceProfile profile(List<LineEntry> rows) {
        int n = rows.size();
        double average = rows.stream().mapToInt(e -> e.text().length()).average().orElse(0);
        double exclamation = rate(rows, "！", "!");
        double question = rate(rows, "？", "?");
        double ellipsis = rate(rows, "…", "‥");
        Map<String, Integer> endingCounts = new LinkedHashMap<>();
        for (LineEntry e : rows) {
            endingCounts.merge(ending(e.text()), 1, Integer::sum);
        }
        List<VoiceProfile.EndingStat> endings = endingCounts.entrySet().stream()
                .sorted(Map.Entry.<String, Integer>comparingByValue().reversed())
                .limit(5)
                .map(en -> new VoiceProfile.EndingStat(en.getKey(), en.getValue()))
                .toList();
        List<VoiceProfile.PronounStat> pronouns = PRONOUN_CANDIDATES.stream()
                .map(p -> new VoiceProfile.PronounStat(p,
                        (int) rows.stream().filter(e -> e.text().contains(p)).count()))
                .filter(s -> s.lines() > 0)
                .toList();
        return new VoiceProfile(n, average, exclamation, question, ellipsis, endings, pronouns);
    }

    private static double rate(List<LineEntry> rows, String first, String second) {
        if (rows.isEmpty()) {
            return 0;
        }
        long hit = rows.stream().filter(e -> e.text().contains(first) || e.text().contains(second)).count();
        return (double) hit / rows.size();
    }

    private static String ending(String text) {
        String t = text.strip();
        while (!t.isEmpty() && TRAILING.indexOf(t.charAt(t.length() - 1)) >= 0) {
            t = t.substring(0, t.length() - 1);
        }
        return t.length() <= 2 ? t : t.substring(t.length() - 2);
    }

    private static int occurrences(String text, String query) {
        if (text == null || query == null || query.isEmpty()) {
            return 0;
        }
        int count = 0;
        for (int i = text.indexOf(query); i >= 0; i = text.indexOf(query, i + query.length())) {
            count++;
        }
        return count;
    }

    private static List<String> names(List<LineEntry> rows) {
        return rows.stream().map(LineEntry::character).distinct().toList();
    }

    private static List<String> works(List<LineEntry> rows) {
        return rows.stream().map(LineEntry::work).distinct().toList();
    }

    private static int clamp(int limit) {
        return Math.max(1, Math.min(limit, MAX_LIMIT));
    }
}
