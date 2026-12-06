# クイックスタート

[English](quickstart.md) | 日本語

次の5つの手順は、約5分で実行できます。見本のプロジェクトを1つ用意し、エージェントに渡る内容を確認して、最初の決定を記録します。下の出力では、ホームディレクトリを `~` と表記しています。

**1. インストールする。** [uv](https://docs.astral.sh/uv/)は、コマンドを専用の環境に入れ、合うPythonが無ければ取得します。

```bash
uv tool install git+https://github.com/t-0hmura/memo-cross
memo-cross init                      # ~/.config/memo-cross/config.json を書く
```

uvを使わない場合は、リポジトリをcloneし、memo-crossを仮想環境にインストールします。

```bash
git clone https://github.com/t-0hmura/memo-cross && cd memo-cross
python3 -m venv "$HOME/.venvs/memo-cross"
"$HOME/.venvs/memo-cross/bin/python" -m pip install .
source "$HOME/.venvs/memo-cross/bin/activate"
memo-cross init
```

**2. プロジェクトを1つ用意する。** プロジェクトは、3つのMarkdownファイルを持つディレクトリです。`AGENTS.md` はプロジェクトのtrackで、目的、現状、今後の作業、守る制約を書きます。

```bash
mkdir -p ~/work/petase-path && cd ~/work/petase-path
cat > AGENTS.md <<'EOF'
# petase-path — PETase の反応経路

## 目的と結論
PETase の反応経路を MLIP で求め（TS・IRC）、障壁を DFT の一点計算で出す。

## 現状
- 2026-11-26：MLIP の scan で TS の候補が 3 つ得られた。

## 今後の作業
1. TS の候補をそれぞれ IRC で確認する。

## 本 project 固有の制約
S1 cluster model の固定原子の一覧を全部の計算で使う。
EOF
printf '# petase-path — 決定\n\n## 決定\n' > DECISIONS.md
printf '# petase-path — LOG\n' > LOG.md
```

memo-crossにプロジェクトの場所を伝えます。次のコマンドは、`memo-cross init` が書いた設定を置き換えます。`"language": "ja"` は、日本語の見出しと出力を選びます。

```bash
cat > ~/.config/memo-cross/config.json <<'EOF'
{
  "store": "~/.memo-cross",
  "language": "ja",
  "hook": {"mode": "layers"},
  "record": {"confirm_similar": true},
  "sources": [
    {"type": "project", "name": "petase-path", "root": "~/work/petase-path"}
  ]
}
EOF
memo-cross check
```

```text
設定 ~/.config/memo-cross/config.json：project 1 件、記録 4 件
問題なし
```

すでにあるディレクトリは、`memo-cross add DIR` の 1 回で登録できます。`sources` に 1 行を足し、`DECISIONS.md` と `LOG.md` が無ければ見出しだけのファイルを書きます。

**3. エージェントに渡る内容を確認する。** `--dry-run` は、clientを使わずに、hookがpromptに加える内容を表示します。

```bash
memo-cross hook claude --dry-run --prompt "petase-path の TS 探索を続けよう。" --cwd ~
```

```text
## UserPromptSubmit（402 字、上限 9500）
memo-cross：project petase-path の状態（~/work/petase-path/AGENTS.md） · 更新 2026-12-05
記録と file・code、決定、制約の食い違いは報告が必要
# petase-path — PETase の反応経路

## 目的と結論
PETase の反応経路を MLIP で求め（TS・IRC）、障壁を DFT の一点計算で出す。
…
```

**4. 決定を記録する。** プロジェクト名の次の引数が決定で、その次がユーザーの言葉です。

```bash
memo-cross record decide petase-path "障壁は ωB97M-V/def2-TZVPD の一点計算で出す" "障壁は ωB97M-V/def2-TZVPD の一点計算で出して。"
memo-cross search "def2-TZVPD"
```

```text
同じ話題（## 決定）の今の決定：無し
DECISIONS.md に足した行（~/work/petase-path/DECISIONS.md）：
D1 2026-12-05 · 障壁は ωB97M-V/def2-TZVPD の一点計算で出す · 「障壁は ωB97M-V/def2-TZVPD の一点計算で出して。」

petase-path:D1  [decision/active] 決定
    障壁は ωB97M-V/def2-TZVPD の一点計算で出す · 「障壁は ωB97M-V/def2-TZVPD の一点計算で出して。」
    ~/work/petase-path/DECISIONS.md:4  (一致した語：def2-tzvpd)
件数：1
```

**5. エージェントを接続する。** 1つ目のコマンドは変更の内容を表示し、`--apply` を付けるとhookとskillを入れます。Codexでは `claude` を `codex` に替えます。

```bash
memo-cross setup claude
memo-cross setup claude --apply
```

この手順の代わりに、プラグインを入れることもできます。プラグインは同じhookとskillを持ちます。

```text
/plugin install memo-cross --marketplace t-0hmura/memo-cross
```

この行はClaude Code 2.1.275以降用です。それより前の版とCodexのコマンドは[setup.ja.md](setup.ja.md#プラグインとしてインストール)にあります。

clientを再起動します。以後は、promptにプロジェクトの名前を入れて、いつもどおり作業します。何かを決めると、エージェントが記録します。

設定のキー、hookを手で設定する方法、毎日の点検は[setup.ja.md](setup.ja.md)で説明しています。
