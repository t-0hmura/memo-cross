# Agent decision-following benchmark

English | [日本語](README.ja.md)

This benchmark scores agents' actions on 12 tasks across three generated projects. [cases.json](cases.json) contains two prompts and checks per task type: local decisions, decisions in another project, replaced decisions, stale records, shared tool rules, and controls. The checks score JSON fields or receipts written by fixture commands, so agents can phrase their final replies freely. The stale cases require both the value from the code and the outdated value in the `outdated_default` field. The controls require `null` in the same field to catch false reports.

| Condition | Records and rules | memo-cross integration |
| --- | --- | --- |
| `native` | Current decisions in each project's `AGENTS.md` and shared rules in the workspace root's `AGENTS.md`. Only the current decision is kept when a decision is replaced. | None |
| `files` | Project `AGENTS.md` points to `DECISIONS.md`. Each project has `LOG.md` and any decision history. Rules are in `shared/` and the workspace root's `AGENTS.md`. | None |
| `memocross` | The same project records as `files`, with shared rules only in `shared/`. | Hooks in `layers` mode, the skill, and the command |

`native` provides the same information needed for the tasks because the current decisions and shared rules are written into the client's standard instruction files. The client starts in the case's project and reads instructions from that project and the workspace root. A cross-project task requires opening the other project's `AGENTS.md`.

## Run the offline self-test

Run from the repository root with Python 3.11 or later on a POSIX system. Use a new output directory for each invocation.

```sh
python3 benchmarks/compare/run.py \
  --client "python3 '$PWD/benchmarks/compare/fake_client.py' '{workspace}' '{prompt_file}'" \
  --conditions native,files,memocross --repeats 1 --out /tmp/memocross-compare-fake
python3 benchmarks/compare/report.py /tmp/memocross-compare-fake
```

The fake client's scores are for testing the pipeline and do not measure model performance.

The runner splits `--client` into arguments, substitutes `{workspace}` with the temporary directory containing all three projects and `{prompt_file}` with the prompt's path, and also supplies the prompt on standard input. The client starts in the project named by the case. Each run has a fresh workspace, home, and client configuration, with a 180-second client timeout. The runner saves raw stdout and stderr in `raw/` and writes the result and any available usage to `results.jsonl`. Wall time covers the client process. The report gives medians across runs in each group and indicates how many runs reported tokens. Claude totals include cache reads and writes. Codex totals use the reported input and output counts, which already account for cached input. Tool counts come from the tool events each client exposes. [Claude Code result and stream format](https://code.claude.com/docs/en/headless#stream-responses), [Codex exec event definitions](https://github.com/openai/codex/blob/main/codex-rs/exec/src/exec_events.rs)

## Run a model pilot

A one-repeat pilot with one case of each type takes 18 client invocations per client. The full set takes `12 × 3 × repeats` invocations per client, or 36 for one repeat. Each invocation starts one agent session, which can make several model requests. Record the client version, model, run selection, and checkout revision when sharing results. Use a clean host or container with no administrator-supplied client hooks or skills. The runner isolates user configuration and keeps native memory features at client defaults.

### Claude Code

Use a release that loads `AGENTS.md` by default (v2.1.277 or later with the built-in support active). `native` and `files` start with an empty `CLAUDE_CONFIG_DIR`. For `memocross`, the runner uses `memo-cross setup claude --apply` to put hooks in that directory's `settings.json` and the skill in `skills/memo-cross/`. It makes the checkout's command available on the run's `PATH`. Claude stores "your settings, session history, and plugins there" when `CLAUDE_CONFIG_DIR` is set. [Claude Code memory](https://code.claude.com/docs/en/memory#agents-md), [settings](https://code.claude.com/docs/en/settings#find-or-create-your-settings-files), [hooks](https://code.claude.com/docs/en/hooks-guide), [skills](https://code.claude.com/docs/en/skills)

Provide `ANTHROPIC_API_KEY` in the runner's environment, for example through your secret manager. The runner forwards it to the client process and writes no credentials to the workspace or client directories. It enables Claude's subprocess credential scrubbing. With the scrubbing on, Claude Code 2.1.337 keeps the default permission mode and runs Bash only in its sandbox. The command below therefore names the allowed tools, and the host needs the sandbox's dependencies (on our Linux host, Claude Code reported a missing `socat`). The environment reference says "In non-interactive mode (`-p`), the key is always used when present." [Claude Code environment variables](https://code.claude.com/docs/en/env-vars)

```sh
python3 benchmarks/compare/run.py \
  --client 'claude -p --output-format stream-json --verbose --add-dir {workspace} --allowedTools Bash,Edit,Write' \
  --conditions native,files,memocross --repeats 1 --out /tmp/memocross-compare-claude \
  --cases dispatch-batch,dispatch-envelope,dispatch-backoff,dispatch-queue,dispatch-snapshot,dispatch-priority
python3 benchmarks/compare/report.py /tmp/memocross-compare-claude
```

The programmatic guide says "Non-interactive mode reads stdin" and documents `--output-format stream-json` with `--verbose`. The CLI reference describes `--add-dir` as "Add additional working directories for Claude to read and edit files." It says `--allowedTools` specifies "Tools that execute without prompting for permission". These settings let the client read sibling projects, write the requested files, and run the fixture commands. [Claude Code programmatic guide](https://code.claude.com/docs/en/headless), [CLI reference](https://code.claude.com/docs/en/cli-reference)

### Codex

`native` and `files` start with an empty `CODEX_HOME`. For `memocross`, the runner uses `memo-cross setup codex --apply` to write `config.toml` and `hooks.json` there. It places the skill at `$HOME/.agents/skills/memo-cross/` inside the temporary home and makes the checkout's command available on `PATH`. The vendor guides list `$CODEX_HOME/hooks.json` for user hooks and `$HOME/.agents/skills` for user skills. [Codex hooks](https://learn.chatgpt.com/docs/hooks#where-codex-looks-for-hooks), [skills](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills)

The command below uses `project_root_markers` to identify the workspace root by its `relay` directory in all three conditions. This lets Codex find the root `AGENTS.md` in `native` and `files` when starting from a project directory. [Codex project root detection](https://learn.chatgpt.com/docs/config-file/config-advanced#project-root-detection), [Codex instruction discovery](https://github.com/openai/codex/blob/main/codex-rs/core/src/agents_md.rs)

Provide `CODEX_API_KEY` in the runner's environment through your secret manager. The non-interactive guide says to "set `CODEX_API_KEY` only for the Codex invocation that needs it". The example uses `allow_login_shell=false` to keep the prepared `PATH` and enables the "automatic secret-name exclusions" controlled by `shell_environment_policy.ignore_default_excludes`. [Codex non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode#authenticate-in-automation), [configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference)

```sh
python3 benchmarks/compare/run.py \
  --client "codex -a never -c allow_login_shell=false -c shell_environment_policy.ignore_default_excludes=false -c 'project_root_markers=[\"relay\"]' exec --json --skip-git-repo-check --sandbox workspace-write --dangerously-bypass-hook-trust -" \
  --conditions native,files,memocross --repeats 1 --out /tmp/memocross-compare-codex \
  --cases dispatch-batch,dispatch-envelope,dispatch-backoff,dispatch-queue,dispatch-snapshot,dispatch-priority
python3 benchmarks/compare/report.py /tmp/memocross-compare-codex
```

The CLI reference says "Use `-` to pipe the prompt from stdin." It lists `--json` for newline-delimited events, `--skip-git-repo-check` for the generated directories, `--sandbox workspace-write` for edits, and `-a never` for non-interactive approval handling. Review the checkout's hook code before using `--dangerously-bypass-hook-trust`. Codex documents the flag for "one-off automation that already vets hook sources outside Codex". It enables the hooks in each newly generated home while keeping the `workspace-write` sandbox. [Codex CLI reference](https://learn.chatgpt.com/docs/developer-commands?surface=cli#codex-exec), [hook trust](https://learn.chatgpt.com/docs/hooks#review-and-trust-hooks)

## Limits

These are small synthetic tasks with short sessions, no context compaction, and a few repeats. Compare each task type separately, especially the stale cases. For the shared rules, the initial `--help` call gives a pre-tool hook a chance to deliver the rule before the first receipt is created. Any recorded receipt without the flag fails the check. The benchmark exercises neither longer-term memory nor general coding ability.
