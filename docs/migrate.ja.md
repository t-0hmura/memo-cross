# 既存のプロジェクトの取り込み

[English](migrate.md) | 日本語

`AGENTS.md` や `CLAUDE.md`、決定の記録、changelog、論文のフォルダが既にあるプロジェクトのための手順です。memo-cross は決まった形の Markdown を読むので、以下の各節で、ファイルの種類ごとにその形へ直します。memo-cross は何も削除しませんが、手順ではファイルを編集するので、branch で作業するか、写しを残してください。以下の例は、日本語の設定（`"language": "ja"`）の書式です。英語の書式は [英語版](migrate.md) にあります。

## エージェントに任せる

手順はエージェントに任せられます。次のような prompt の path を自分の path に替えて貼ってください。

> memo-cross の docs/migrate.ja.md を読んで、~/work/petase-md のプロジェクトを memo-cross に取り込んで。既存のファイルは残して。変更の前に計画を見せて。各決定の日付と私の言葉は、その決定を書いたノートから取って。最後に `memo-cross check --records` を実行して、表示された内容を教えて。

## プロジェクトに必要な物

プロジェクトは、root に 3 つのファイルを持ち、設定に 1 項目を持つディレクトリです。

| ファイル | memo-cross が読む形 |
|---|---|
| `AGENTS.md` | プロジェクトの track。`## 目的と結論`、`## 現状`、`## 今後の作業`、`## 本 project 固有の制約` の節を持ちます。 |
| `DECISIONS.md` | `## 決定` か話題の見出しの下に、決定 1 件を 1 行で書きます：`D<n> YYYY-MM-DD · 本文 · 「言葉」`。 |
| `LOG.md` | 項目ごとに 1 つの節を書きます：`## YYYY-MM-DD 題`。 |

`memo-cross check` は不足しているファイルを報告します。`DECISIONS.md` が無い間、`memo-cross record` は決定を書き込みません。`memo-cross add` は、設定に項目を足し、見出しだけの 2 つのファイルを書きます。これで始められます。

```bash
memo-cross add ~/work/petase-md
```

```text
memo-cross：/home/you/work/petase-md を petase-md として /home/you/.config/memo-cross/config.json に登録
memo-cross：/home/you/work/petase-md/DECISIONS.md を作成
memo-cross：/home/you/work/petase-md/LOG.md を作成
```

プロジェクトの名前は、`--name` を付けなければディレクトリの名前になります。見出しは、設定の `language` の言語で書きます。すでにあるファイルと、設定のほかの行は変えません。

よく参照する記録には、別の検索語を `memo-cross record keywords ID "a, b"` で追加するようエージェントに指示します。

すべての書式は [records.ja.md](records.ja.md) で説明しています。

## 形の違う track

**`CLAUDE.md` だけのプロジェクト。** プロジェクトの記述を `AGENTS.md` に移し、`CLAUDE.md` には `@AGENTS.md` の 1 行を残します。Claude Code はこの行から track を読み込み、Codex は `AGENTS.md` を直接読みます。

**見出しが違う場合。** hook が出すのは、目的、現状、今後の作業、制約の節です。ほかの見出しの節はファイルに残ります。自分の見出しを読ませる方法は 2 つあります。

1 つは、見出しを `## 目的と結論`、`## 現状`、`## 今後の作業`、`## 本 project 固有の制約` に改める方法です。プロジェクトごとに見出しが違う場合は、こちらが向いています。

もう 1 つは、設定の `words` で見出しを対応づける方法です。対応は設定の全プロジェクトに適用されるので、すべてのプロジェクトが同じ見出しを使っている場合に使います。

```json
{
  "language": "ja",
  "words": {"track_purpose": "概要", "track_state": "今の状態", "track_todo": "やること", "track_constraints": "決まり"}
}
```

`words` のほかのキーは [setup.ja.md](setup.ja.md#既存の記録) にあります。

**現状の項目。** 各項目は、`- 2026-11-22：200 ns の本計算を 3 本終えた。` のように、日付で始まる箇条書きにします。hook は新しい 2 項目を出します。

**制約。** 各制約には、`S1 本計算の軌跡は消さない（ほかの project が読む）。` のように番号を付けます。番号の無い制約は、`memo-cross check --records` が報告します。

```text
問題：~/work/petase-md/AGENTS.md:13	形に合わない行（本 project 固有の制約）	- 本計算の軌跡は消さない（ほかの project が読む）。
```

## ノート、ADR、会話の log にある決定

決定は、`DECISIONS.md` に 1 件 1 行で記録します。番号、日付、決めた内容、「」に入れたユーザーの言葉を書きます。決定が書かれていた元のファイルは、そのまま残せます。

**過去の決定。** この形で、古い順に、決めた日の日付で `DECISIONS.md` に書きます。ADR のファイルからは、日付と題を取り、理由を述べた文を引用します。

```markdown
## 設定
D1 2026-10-02 · 力場は ff14SB、水は TIP3P にする（docs/adr/0001-force-field.md） · 「前の計算と同じ設定で」
```

**前の決定を置き換えた決定。** 本文を `D<n> を置き換え：` で始めます。前の決定は有効でなくなり、2 つ目のコマンドがその行を `log/decisions_replaced.md` へ移します。

```bash
printf 'D2 2026-11-05 · D1 を置き換え：力場は ff19SB、水は OPC にする · 「ff19SB には OPC」\n' >> DECISIONS.md
memo-cross record index petase-md --move-replaced
memo-cross history petase-md D2
```

**会話の log にある決定。** `memo-cross sessions -q TEXT` は、Claude Code と Codex の過去の session でユーザーが述べたことを検索します。エージェントに、そこで見つけた決定を日付とともに一覧にさせ、書き込む前に一覧を確認してください。

**これからの決定。** 新しい決定は `memo-cross record decide` で書きます。このコマンドは番号と日付を付け、同じ話題の今の決定を表示します。話題は `DECISIONS.md` の `##` 見出しです。その話題の最初の決定を記録する前に、見出しをファイルに足してください。

```bash
memo-cross record decide petase-md "本計算は 1 本 200 ns 流す" "毎回 200 ns まで流して" --topic 設定
```

## changelog や日誌を `LOG.md` にする

`LOG.md` は項目ごとに 1 つの節を持ち、各見出しは日付で始まります。changelog や日誌の見出しを、この形に書き直します。

```markdown
## 2026-11-01 プロトン化状態の設定
- 触媒の His を HID にした。

## 2026-10-10 系の作成
- PET の断片が結合した PETase の系を組んだ。
```

memo-cross は新しい項目を先頭に足します。`memo-cross nightly` は、今月より前の月の節を `log/YYYY-MM.md` へ移します。移した節も `memo-cross search` で見つかります。

## 複数のプロジェクト

各プロジェクトは `sources` の 1 行です。`memo-cross add` がその行を足します。自分で書いても構いません。`aliases`（`memo-cross add` の `--alias`）は、prompt でそのプロジェクトを指すほかの名前です。

```json
{
  "language": "ja",
  "sources": [
    {"type": "project", "name": "petase-path", "root": "~/work/petase-path", "aliases": ["PETase path", "TS 探索"]},
    {"type": "project", "name": "petase-md", "root": "~/work/petase-md"},
    {"type": "project", "name": "mlip-bench", "root": "~/work/mlip-bench"}
  ],
  "exclude_paths": ["~/work/petase-md/private"]
}
```

memo-cross は、プロジェクトの root にある `20261120_ts_scan/` のような日付のついた作業ディレクトリの `README.md` と報告も読みます。読ませない場合は、source に `"dated": false` を足します。

## ノートと論文

**ノートと知識のファイル。** `markdown` source は、root の下にあるすべての `.md` ファイルから、`##` 節ごとに 1 件の記録を作ります。

```json
{"type": "markdown", "name": "notes", "root": "~/notes", "scope": "global"}
```

**論文の棚。** `bookshelf` source は、論文ごとに 1 つのディレクトリがあり、その中に `ABSTRACT.md` があることを前提にします。最初の見出しが題になり、`- 著者:` や `- 年:` の行が一覧の著者と年になります。

```markdown
# MACE: Higher Order Equivariant Message Passing Neural Networks for Fast and Accurate Force Fields

- 著者: Batatia I, Kovács D P, Simm G N C, Ortner C, Csányi G
- 年: 2022
- arXiv: 2206.07697

## 要約
MACE は、高次の多体 message を使う等変な message passing neural network である。
```

```json
{"type": "bookshelf", "root": "~/papers"}
```

`memo-cross shelf catalog` は、棚の root に `CATALOG.tsv` を書きます。このファイルができると、そこに載っている論文だけが記録になるので、論文を足したらもう一度実行してください。`memo-cross nightly` も同じ処理を実行します。`memo-cross check --records` は、論文より上の各ディレクトリに、その中身を並べた `INDEX.md` を求めます。`memo-cross papers --update` は、全文検索のために PDF の本文を取り出します。これには `pypdf` が必要です。

## 結果の確認

```bash
memo-cross check                      # プロジェクト、記録、不足しているファイル
memo-cross check --records            # 記録の書式と参照
memo-cross decisions petase-md        # 有効な決定を 1 件 1 行で
memo-cross search "プロトン化"        # 自分の記録にある語
memo-cross recall petase-md --task "軌跡をクラスタリングする"
memo-cross hook claude --dry-run --prompt "petase-md の軌跡をクラスタリングして。" --cwd ~
```

`recall` は、そのプロジェクトについて hook がエージェントに渡す内容を表示し、hook が 1 行の参照に使う名前の索引も更新します。`recall` を実行しない場合、hook がファイルの変更を調べるのは多くても 2 分に 1 回なので、足したばかりの論文やプロジェクトは、次の prompt の参照に出ないことがあります。

最後のコマンドは、プロジェクトの名前を入れた prompt に付く内容を表示します。

```text
memo-cross：project petase-md の状態（~/work/petase-md/AGENTS.md） · 更新 2026-11-22
記録と file・code、決定、制約の食い違いは報告が必要
# petase-md — PETase の MD

## 目的と結論
PET の断片が結合した PETase の MD を流す。
…
```

## 元に戻す

記録は自分のファイルにあるので、memo-cross が無くても読めます。memo-cross を外すときは、次の場所に書かれた物を元に戻します。

| 場所 | memo-cross が書いた物 | 戻し方 |
|---|---|---|
| プロジェクト | `record` が `DECISIONS.md`、`LOG.md`、`AGENTS.md` に足した行、`log/` の下のファイル、空の `.record.lock` | 普通の Markdown なので、残しても問題ありません。前のファイルに戻すときは、版の管理を使います。 |
| 棚 | `CATALOG.tsv` | 削除します。 |
| client | `~/.claude/settings.json` の hook の項目。Codex では `~/.codex/hooks.json` の項目と `~/.codex/config.toml` の `hooks = true`。`skills/memo-cross` の skill | `memo-cross setup` は、前からあった設定ファイルの隣に `.bak` の写しを保存しています。その写しを戻すか、コマンドが `memo_cross hook` を実行する項目を削除します。skill のディレクトリも削除します。 |
| 設定 | `~/.config/memo-cross/config.json` | 削除します。 |
| store | `~/.memo-cross`。`memo-cross note` で書いたノウハウとノートが入っています | ノートが必要なら残し、不要なら削除します。 |
| 状態 | `~/.local/state/memo-cross` と、システムの一時ディレクトリにある、`memo-cross-*` という名前のディレクトリ | 削除します。cache と索引は、memo-cross がファイルから作り直します。 |

`memo-cross nightly` の cron の行を足していた場合は、その行も削除します。
