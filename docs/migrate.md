# Bringing existing projects in

English | [日本語](migrate.ja.md)

This guide is for projects that already have notes: an `AGENTS.md` or a `CLAUDE.md`, decision records, a changelog, a folder of papers. memo-cross reads Markdown in a fixed shape, and each section below brings one kind of file into that shape. memo-cross deletes nothing, but the steps edit your files, so work on a branch or keep a copy.

## Ask your agent

The agent can do the steps for you. Paste a prompt such as this one, with your own path.

> Read docs/migrate.md of memo-cross and bring the project in ~/work/petase-md into memo-cross. Keep my existing files. Show me the plan before you change anything. Take the date and my words of each decision from the note where it was made. At the end, run `memo-cross check --records` and tell me what it prints.

## What a project needs

A project is a directory with three files in its root and one entry in the config.

| File | What memo-cross expects |
|---|---|
| `AGENTS.md` | The project track, with the sections `## Purpose`, `## State`, `## To-do` and `## Constraints`. |
| `DECISIONS.md` | One line per decision under `## Decisions` or a topic heading: `D<n> YYYY-MM-DD · text · "words"`. |
| `LOG.md` | One section per entry: `## YYYY-MM-DD title`. |

`memo-cross check` reports a file that is missing, and `memo-cross record` refuses to write a decision while `DECISIONS.md` is missing. `memo-cross add` adds the entry to the config and writes the two files with only their headings, which is enough to start.

```bash
memo-cross add ~/work/petase-md
```

```text
memo-cross: registered /home/you/work/petase-md as petase-md in /home/you/.config/memo-cross/config.json
memo-cross: wrote /home/you/work/petase-md/DECISIONS.md
memo-cross: wrote /home/you/work/petase-md/LOG.md
```

The project takes the directory's name unless you pass `--name`. Files that are already there stay as they are, and so does the rest of the config.

Ask the agent to add alternative search terms to frequently used records with `memo-cross record keywords ID "a, b"`.

[records.md](records.md) describes every format in full.

## A track in another shape

**A project with only `CLAUDE.md`.** Move the project notes into `AGENTS.md` and leave one line, `@AGENTS.md`, in `CLAUDE.md`. Claude Code then loads the track through that line, and Codex reads `AGENTS.md` directly.

**Other headings.** The hook shows the sections for the purpose, the state, the to-dos and the constraints. Sections with other headings stay in the file. There are two ways to make your headings count.

Rename them to `## Purpose`, `## State`, `## To-do` and `## Constraints`. This is the better way when your projects differ from each other.

Or map your headings in the config with `words`. The mapping applies to every project in the config, so use it when all your projects share the same headings.

```json
{
  "words": {"track_purpose": "Overview", "track_state": "Current state", "track_todo": "To do", "track_constraints": "Rules"}
}
```

[setup.md](setup.md#existing-notes) lists the other keys of `words`.

**State entries.** Write each entry as a list item that starts with its date, such as `- 2026-11-22: Three 200 ns production runs are done.` The hook shows the two newest entries.

**Constraints.** Give each constraint an ID: `S1 Keep the production trajectories; other projects read them.` A constraint without an ID is reported by `memo-cross check --records`.

```text
problem: ~/work/petase-md/AGENTS.md:13	Malformed line (Constraints)	- Keep the production trajectories; other projects read them.
```

## Decisions in notes, ADR files and chat logs

A decision becomes one line in `DECISIONS.md`: its number, its date, what was decided, and your words in quotation marks. The file where it was written can stay where it is.

**Past decisions.** Write them into `DECISIONS.md` in that form, oldest first, with the dates on which they were made. For an ADR file, take the date and the title from the file and quote the sentence that gives the reason.

```markdown
## Setup
D1 2026-10-02 · Use ff14SB with TIP3P water (docs/adr/0001-force-field.md) · "the same setup as the earlier runs"
```

**A decision that replaced an earlier one.** Start its text with `replaces D<n>:`. The earlier decision is then no longer active, and the second command moves its line to `log/decisions_replaced.md`.

```bash
printf 'D2 2026-11-05 · replaces D1: Use ff19SB with OPC water · "ff19SB goes with OPC"\n' >> DECISIONS.md
memo-cross record index petase-md --move-replaced
memo-cross history petase-md D2
```

**Decisions in chat logs.** `memo-cross sessions -q TEXT` searches what you said in past Claude Code and Codex sessions. Ask the agent to list the decisions it finds there with their dates, and check the list before it writes them.

**From now on.** New decisions go through `memo-cross record decide`, which numbers them, dates them and shows the current decisions on the same topic. A topic is a `##` heading in `DECISIONS.md`. Add the heading to the file before you record the first decision under it.

```bash
memo-cross record decide petase-md "Run each production run for 200 ns" "200 ns for every run" --topic Setup
```

## A changelog or a journal as `LOG.md`

`LOG.md` holds one section per entry, and each heading starts with the date. Rewrite the headings of a changelog or a journal to that form.

```markdown
## 2026-11-01 Protonation states set
- The catalytic His as HID.

## 2026-10-10 System built
- PETase with a bound PET fragment.
```

memo-cross adds new entries at the top. `memo-cross nightly` moves the sections of earlier months to `log/YYYY-MM.md`, where `memo-cross search` still finds them.

## Several projects

Each project is one line in `sources`. `memo-cross add` appends the line, or you can write it yourself. `aliases` (`--alias` of `memo-cross add`) are other names that your prompts use for the project.

```json
{
  "sources": [
    {"type": "project", "name": "petase-path", "root": "~/work/petase-path", "aliases": ["PETase path", "TS search"]},
    {"type": "project", "name": "petase-md", "root": "~/work/petase-md"},
    {"type": "project", "name": "mlip-bench", "root": "~/work/mlip-bench"}
  ],
  "exclude_paths": ["~/work/petase-md/private"]
}
```

memo-cross also reads the `README.md` and the reports in dated working directories such as `20261120_ts_scan/` under a project root. Add `"dated": false` to a source to skip them.

## Notes and papers

**Notes and knowledge files.** A `markdown` source makes one record from each `##` section of every `.md` file under its root.

```json
{"type": "markdown", "name": "notes", "root": "~/notes", "scope": "global"}
```

**A shelf of papers.** A `bookshelf` source expects one directory per paper with an `ABSTRACT.md` in it. The first heading is the title, and lines such as `- Authors:` and `- Year:` give the catalog its author and year.

```markdown
# MACE: Higher Order Equivariant Message Passing Neural Networks for Fast and Accurate Force Fields

- Authors: Batatia I, Kovács D P, Simm G N C, Ortner C, Csányi G
- Year: 2022
- arXiv: 2206.07697

## Summary
MACE is an equivariant message passing neural network that uses higher body order messages.
```

```json
{"type": "bookshelf", "root": "~/papers"}
```

`memo-cross shelf catalog` writes `CATALOG.tsv` in the root of the shelf. Once this file exists, only the papers that it lists are records, so run the command again after you add a paper. `memo-cross nightly` also runs it. `memo-cross check --records` asks for an `INDEX.md` that lists the entries of each directory above the papers. `memo-cross papers --update` extracts the text of the PDF files for full-text search and requires `pypdf`.

## Check the result

```bash
memo-cross check                      # projects, records and missing files
memo-cross check --records            # the form of the records and the references
memo-cross decisions petase-md        # the active decisions, one line each
memo-cross search "protonation"       # a word from your own notes
memo-cross recall petase-md --task "cluster the trajectories"
memo-cross hook claude --dry-run --prompt "Cluster the trajectories of petase-md." --cwd ~
```

`recall` prints what the hook will give the agent for the project, and it also refreshes the index of names that the hook uses for its one-line references. Without it, the hook looks for changed files at most every two minutes, so a paper or a project that you have just added can be missing from the references of the next prompt.

The last command shows what a prompt that names the project receives.

```text
memo-cross: state of project petase-md (~/work/petase-md/AGENTS.md) · updated 2026-11-22
If a record, the files or code, a decision and a constraint disagree, report it.
# petase-md — Project track

## Purpose
Run MD of PETase with a bound PET fragment.
…
```

## Going back

memo-cross keeps your records in your own files, so they remain readable without it. To remove memo-cross, undo what it wrote in these places.

| Place | What memo-cross wrote | How to undo it |
|---|---|---|
| The project | Lines that `record` added to `DECISIONS.md`, `LOG.md` and `AGENTS.md`, the files under `log/`, and an empty `.record.lock` | They are plain Markdown and can stay. Use your version control to go back to the earlier files. |
| The shelf | `CATALOG.tsv` | Delete it. |
| The client | The hook entries in `~/.claude/settings.json`, or in `~/.codex/hooks.json` with `hooks = true` in `~/.codex/config.toml`, and the skill in `skills/memo-cross` | Restore the `.bak` copy that `memo-cross setup` saved next to each settings file that existed before, or delete the entries whose command runs `memo_cross hook`. Delete the skill directory. |
| The config | `~/.config/memo-cross/config.json` | Delete it. |
| The store | `~/.memo-cross`, which holds the know-how and notes written with `memo-cross note` | Keep it if you want those notes, or delete it. |
| The state | `~/.local/state/memo-cross` and the directories named `memo-cross-*` under the system's temporary directory | Delete them. memo-cross rebuilds the cache and the index from your files. |

If you added a cron line for `memo-cross nightly`, remove it as well.
