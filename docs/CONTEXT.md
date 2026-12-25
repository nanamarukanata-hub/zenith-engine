# 1.0.0 の出発点

2026-12-25 に実物で確かめたことだけを書く。推測には「未確認」と付ける。

## 現物

| 物 | 状態 |
|---|---|
| 0.1.0（公開済み） | Java のサーバーと、Python のクライアント。台詞集の検索と、数え上げの声プロファイル |
| ZENITH Novel 1.7.0（公開済み） | 書き方の資料21本と、Python の検査。次の版として作っていた本体は、このリポジトリへ移した |
| 移した本体 | 作品の正本、工程、検査、台本、判定、縦書きの本。標準ライブラリだけで動く |

## 移設の前後で同じだった値

| 測ったもの | 値 |
|---|---|
| 欠陥の検出（開発用96件／確認用24件） | 90／17 |
| 正常稿への誤り（32件／14件） | 0／0 |
| 想起（開発用20問／確認用20問、上位10件） | 18／20 |

## 導入先の決まり（公式の文書と、実物で確認）

| 導入先 | 要点 | 出典 |
|---|---|---|
| Claude Code | `.claude-plugin/plugin.json`。直下の `mcp.json` は読まない | https://code.claude.com/docs/en/plugins-reference |
| Codex | 直下の `plugin.json` と `extensions["com.openai"]`。一覧は `.agents/plugins/marketplace.json` | https://developers.openai.com/plugins/build/plugins.md |
| Hermes Agent | 1.0.6 で確認。直下の `plugin.json` は 1.0.0 だけ。`--ref` は40桁のコミット | https://github.com/NousResearch/hermes-agent |
| Gemini CLI | `gemini-extension.json`。`hooks/hooks.json` と `agents/` を自動で読む | https://geminicli.com/docs/extensions/reference/ |
| OpenCode | `.claude/skills`・`.agents/skills`・`.opencode/skills` を読む | https://opencode.ai/docs/skills/ |
| 汎用 | `npx skills add 所有者/リポジトリ` | https://github.com/vercel-labs/skills |

## 最大の未知

- 話し方の特徴だけで、台詞10行から話者を8割当てられるか。試作は69.8%で、届く保証は無い。
- エンジンを使った稿が、使わない稿より選ばれるか。節目8で、書き手を伏せて比べる。
- 声の検定は公有の戯曲で行う。現代のラノベやゲームで同じ値が出るかは、未確認。
