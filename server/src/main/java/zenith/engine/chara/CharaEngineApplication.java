package zenith.engine.chara;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.ConfigurationPropertiesScan;

/**
 * ZENITH Engine — キャラ索引サービス。
 * 利用者が手元で構築した原作キャラ索引を読み、話者帰属つき台詞の検索と
 * 声サンプルの取得を提供する。索引データそのものはこのリポジトリに含めない。
 */
@SpringBootApplication
@ConfigurationPropertiesScan
public class CharaEngineApplication {

    public static void main(String[] args) {
        SpringApplication.run(CharaEngineApplication.class, args);
    }
}
