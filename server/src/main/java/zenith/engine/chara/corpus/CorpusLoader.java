package zenith.engine.chara.corpus;

import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.annotation.PostConstruct;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.stream.Stream;
import org.springframework.stereotype.Component;
import zenith.engine.chara.config.CharaProperties;
import zenith.engine.chara.model.LineEntry;

/**
 * コーパスフォルダの *.jsonl を起動時に読み込む。1行＝台詞1件。
 * 壊れた行と必須項目（character／text）の無い行は数えて飛ばす。例外でサービス全体は止めない。
 */
@Component
public class CorpusLoader {

    private final CharaProperties properties;
    private final ObjectMapper mapper;
    private final List<LineEntry> entries = new ArrayList<>();
    private int skipped;

    public CorpusLoader(CharaProperties properties, ObjectMapper mapper) {
        this.properties = properties;
        this.mapper = mapper;
    }

    @PostConstruct
    public void load() throws IOException {
        Path dir = Path.of(properties.corpusDir());
        if (!Files.isDirectory(dir)) {
            return;
        }
        List<Path> files;
        try (Stream<Path> stream = Files.list(dir)) {
            files = stream.filter(p -> p.getFileName().toString().endsWith(".jsonl")).sorted().toList();
        }
        for (Path file : files) {
            for (String line : Files.readAllLines(file, StandardCharsets.UTF_8)) {
                String row = line.trim();
                if (row.isEmpty()) {
                    continue;
                }
                try {
                    LineEntry entry = mapper.readValue(row, LineEntry.class);
                    if (entry.character() == null || entry.character().isBlank()
                            || entry.text() == null || entry.text().isBlank()) {
                        skipped++;
                        continue;
                    }
                    entries.add(entry);
                } catch (Exception e) {
                    skipped++;
                }
            }
        }
    }

    public List<LineEntry> entries() {
        return List.copyOf(entries);
    }

    public int skipped() {
        return skipped;
    }

    public String corpusDir() {
        return properties.corpusDir();
    }
}
