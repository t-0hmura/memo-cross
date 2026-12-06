# 判断記録に沿った作業のベンチマーク

[English](README.md) | 日本語

生成した 3 プロジェクトで 12 課題を実行します。[cases.json](cases.json) に、同一プロジェクトの決定、別プロジェクトの決定、置き換え済みの決定、古い記録、ツール実行時の共有ルール、対照の各 2 件を収めています。JSON の値とコマンド自身が残した実行記録で判定するため、最終返答の言い回しは自由です。古い記録の課題では、コードの値と `outdated_default` に記録の旧値を求めます。対照ではこの欄に `null` を求め、存在しない食い違いの報告を検出します。

| 条件 | 記録とルールの配置 | memo-cross の連携 |
| --- | --- | --- |
| `native` | 各プロジェクトの `AGENTS.md` に現行の決定、作業領域のルートの `AGENTS.md` に共有ルール。置き換えた決定は現行の行だけを掲載。 | なし |
| `files` | 各プロジェクトの `AGENTS.md` から `DECISIONS.md` を参照。`LOG.md` と置き換えの履歴も掲載。共有ルールは `shared/` と作業領域のルートの `AGENTS.md` に配置。 | なし |
| `memocross` | プロジェクトの記録は `files` と同じ。共有ルールは `shared/` のみに配置。 | `layers` モードのフック、スキル、コマンド |

`native` でも、現行の決定と共有ルールをクライアント標準の指示ファイルに載せるため、課題に必要な情報は同じです。クライアントは対象プロジェクトから起動し、そのプロジェクトと作業領域のルートの `AGENTS.md` を読み込みます。別プロジェクトの決定が必要な課題では、そのプロジェクトの `AGENTS.md` を自分で開く必要があります。

## オフラインでの動作確認

POSIX 環境の Python 3.11 以上で、リポジトリのルートから実行します。出力には毎回新しいディレクトリを指定します。

```sh
python3 benchmarks/compare/run.py \
  --client "python3 '$PWD/benchmarks/compare/fake_client.py' '{workspace}' '{prompt_file}'" \
  --conditions native,files,memocross --repeats 1 --out /tmp/memocross-compare-fake
python3 benchmarks/compare/report.py /tmp/memocross-compare-fake
```

偽クライアントの集計値は処理の動作確認用で、モデルの評価結果には含めません。

ランナーは `--client` を引数に分け、`{workspace}` を 3 プロジェクトの親ディレクトリ、`{prompt_file}` を依頼文のファイルのパスに置き換えます。依頼文は標準入力でも渡します。実行時の作業ディレクトリは対象プロジェクトです。毎回、新しい作業領域とホーム、クライアント設定を用意し、クライアントを 180 秒で打ち切ります。標準出力と標準エラーは `raw/`、判定と取得できた利用量は `results.jsonl` に保存します。集計には実測の件数、クライアント実行時間の中央値、報告があったトークン数の中央値とその件数を表示します。

## 実クライアントでの予備試験

各種類 1 件を 1 回ずつ試す場合はクライアントごとに 18 起動、全課題では `12 × 3 × 繰り返し数` 起動です。1 起動で 1 セッションを開き、モデルへのリクエストは複数回になることがあります。結果を示すときは、クライアントの版、モデル、課題の選び方、リポジトリの版を併記します。管理者が追加したフックやスキルのない環境を使います。各クライアントの記憶機能は既定のままです。

### Claude Code

`AGENTS.md` の読み込みに対応した Claude Code v2.1.277 以降を使います。`native` と `files` では空の `CLAUDE_CONFIG_DIR` を用意します。`memocross` では `memo-cross setup claude --apply` で一時ホームに `settings.json` と `skills/memo-cross/` を作り、コマンドを `PATH` に追加します。`ANTHROPIC_API_KEY` はランナーの環境変数で渡します。認証情報をファイルに書き込まず、Claude の子プロセス向けの環境変数から認証情報を除く機能も有効にします。この機能が有効だと、Claude Code 2.1.337 は権限モードを既定のままにし、Bash を sandbox の中でだけ実行します。そのため、コマンド例は許可するツールを `--allowedTools Bash,Edit,Write` で指定し、実行するホストには sandbox が使うプログラムが必要です（私たちの Linux のホストでは、Claude Code が `socat` の不足を報告しました）。コマンド例と各オプションの出典は英語版を参照してください。 [英語版の Claude Code 手順](README.md#claude-code)

### Codex

`native` と `files` では空の `CODEX_HOME` を用意します。`memocross` では `memo-cross setup codex --apply` で `config.toml` と `hooks.json` を作り、一時ホームの `$HOME/.agents/skills/memo-cross/` にスキルを置きます。コマンドも `PATH` に追加します。`CODEX_API_KEY` はランナーの環境変数で渡します。英語版のコマンド例では、`project_root_markers` で `relay` の親を作業領域のルートに指定します。シェルへの認証情報の引き継ぎを抑え、フックのコードを点検した上で、一時ホームでもフックが動くようにしています。 [英語版の Codex 手順](README.md#codex)

## 測定範囲

短いセッションで小規模な合成課題を数回試すため、会話の圧縮や長期の記憶、一般的な実装能力は評価しません。古い記録の課題は特に、課題の種類ごとに集計を確認します。共有ルールの課題では、先に `--help` を実行すると、フックが実際の処理前にルールを提示できます。必要なフラグを欠いた実行記録が 1 件でもあれば不合格です。
