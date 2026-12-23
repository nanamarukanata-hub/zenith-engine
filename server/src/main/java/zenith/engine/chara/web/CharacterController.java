package zenith.engine.chara.web;

import java.util.List;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;
import zenith.engine.chara.corpus.CharacterIndex;
import zenith.engine.chara.model.CharacterSummary;
import zenith.engine.chara.model.VoiceResponse;

/** キャラの一覧と、声サンプル（再現の根拠）の取得。 */
@RestController
@RequestMapping("/api")
public class CharacterController {

    private final CharacterIndex index;

    public CharacterController(CharacterIndex index) {
        this.index = index;
    }

    @GetMapping("/characters")
    public List<CharacterSummary> characters() {
        return index.summaries();
    }

    /**
     * 指定キャラの声プロファイルと台詞サンプルを返す。
     * work／scene で絞れる。profile は絞る前の全台詞から数える。
     */
    @GetMapping("/characters/{characterId}/voice")
    public VoiceResponse voice(@PathVariable String characterId,
                               @RequestParam(required = false) String work,
                               @RequestParam(required = false) String scene,
                               @RequestParam(defaultValue = "20") int limit) {
        if (!index.contains(characterId)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "unknown characterId: " + characterId);
        }
        return index.voice(characterId, work, scene, limit);
    }
}
