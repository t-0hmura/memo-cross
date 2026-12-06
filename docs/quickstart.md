# Quick start

English | [日本語](quickstart.ja.md)

The five steps below take about five minutes. They set up one sample project, show what the agent will receive and record a first decision. In the outputs below, `~` stands for your home directory.

**1. Install.** [uv](https://docs.astral.sh/uv/) puts the command in its own environment and downloads a suitable Python if the system has none.

```bash
uv tool install git+https://github.com/t-0hmura/memo-cross
memo-cross init                      # writes ~/.config/memo-cross/config.json
```

Without uv, clone the repository and install memo-cross into a virtual environment.

```bash
git clone https://github.com/t-0hmura/memo-cross && cd memo-cross
python3 -m venv "$HOME/.venvs/memo-cross"
"$HOME/.venvs/memo-cross/bin/python" -m pip install .
source "$HOME/.venvs/memo-cross/bin/activate"
memo-cross init
```

**2. Describe one project.** A project is a directory with three Markdown files. `AGENTS.md` is the project track: what the project is for, where it stands, what is open and what must hold.

```bash
mkdir -p ~/work/petase-path && cd ~/work/petase-path
cat > AGENTS.md <<'EOF'
# petase-path — Project track

## Purpose
Find the reaction path of PETase with an MLIP (TS and IRC) and compute the barrier with DFT single points.

## State
- 2026-11-26: The MLIP scan gave three TS candidates.

## To-do
1. Confirm each TS candidate with IRC.

## Constraints
S1 Use the frozen-atom list of the cluster model in every calculation.
EOF
printf '# petase-path — Decisions\n\n## Decisions\n' > DECISIONS.md
printf '# petase-path — Log\n' > LOG.md
```

Tell memo-cross where the project is. The command below replaces the config that `memo-cross init` wrote.

```bash
cat > ~/.config/memo-cross/config.json <<'EOF'
{
  "store": "~/.memo-cross",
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
config ~/.config/memo-cross/config.json: 1 projects, 4 records
no problems
```

For a directory that you already have, `memo-cross add DIR` does this in one step: it adds the line to `sources` and writes `DECISIONS.md` and `LOG.md` with their headings if they are missing.

**3. See what the agent will receive.** `--dry-run` prints what the hook would add to a prompt, without a client.

```bash
memo-cross hook claude --dry-run --prompt "Let's continue the TS search in petase-path." --cwd ~
```

```text
## UserPromptSubmit (582 characters, limit 9500)
memo-cross: state of project petase-path (~/work/petase-path/AGENTS.md) · updated 2026-12-05
If a record, the files or code, a decision and a constraint disagree, report it.
# petase-path — Project track

## Purpose
Find the reaction path of PETase with an MLIP (TS and IRC) and compute the barrier with DFT single points.
…
```

**4. Record a decision.** The first argument after the project is the decision, and the second is what you said.

```bash
memo-cross record decide petase-path "Use ωB97M-V/def2-TZVPD for the barrier" "Use ωB97M-V/def2-TZVPD single points for the barrier."
memo-cross search "def2-TZVPD"
```

```text
Current decisions under ## Decisions: none
Added to DECISIONS.md (~/work/petase-path/DECISIONS.md):
D1 2026-12-05 · Use ωB97M-V/def2-TZVPD for the barrier · "Use ωB97M-V/def2-TZVPD single points for the barrier."

petase-path:D1  [decision/active] Decisions
    Use ωB97M-V/def2-TZVPD for the barrier · "Use ωB97M-V/def2-TZVPD single points for the barrier."
    ~/work/petase-path/DECISIONS.md:4  (matched: def2-tzvpd)
total: 1
```

**5. Connect your agent.** The first command previews the changes, and `--apply` installs the hooks and the skill. Use `codex` in place of `claude` for Codex.

```bash
memo-cross setup claude
memo-cross setup claude --apply
```

You can install the plugin in place of this step. It carries the same hooks and the skill.

```text
/plugin install memo-cross --marketplace t-0hmura/memo-cross
```

This line is for Claude Code 2.1.275 or later. [setup.md](setup.md#install-as-a-plugin) gives the commands for earlier versions and for Codex.

Restart the client. From now on, name the project in a prompt and work as usual. When you decide something, the agent records it.

[setup.md](setup.md) covers the configuration keys, the manual setup of the hooks and the daily upkeep.
