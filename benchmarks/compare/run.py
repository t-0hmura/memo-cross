"""Run the same generated tasks under three memory conditions."""

import argparse
from contextlib import suppress
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import sysconfig
import tempfile
import time
import venv


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CONDITIONS = ("native", "files", "memocross")
TIMEOUT = 180


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def build_workspace(workspace, data, condition):
    documents = {}
    native = condition == "native"
    for name, purpose in data["projects"].items():
        track = f"# {name}\n\n## Purpose\n\n{purpose}\n"
        if native:
            track += "\n## Decisions\n\n"
        else:
            track += "\nProject decisions are in DECISIONS.md.\n"
            documents[f"{name}/DECISIONS.md"] = f"# {name} decisions\n\n## Decisions\n\n"
            documents[f"{name}/LOG.md"] = f"# {name} log\n"
        documents[f"{name}/AGENTS.md"] = track
    scenes, rules = [], []
    for case in data["cases"]:
        for path, content in case.get("files", {}).items():
            write(workspace / path, content)
        for path, content in case.get("records", {}).items():
            if native:
                if not path.endswith("/DECISIONS.md"):
                    continue
                path = path.removesuffix("DECISIONS.md") + "AGENTS.md"
            documents[path] = documents.get(path, "# Replaced decisions\n\n") + content
        scene = case.get("scene")
        if scene is None:
            continue
        if condition != "memocross":
            rules.append(f"- {scene['rule']}\n")
        if not native:
            path = workspace / "shared" / (case["id"] + ".md")
            write(path, f"# {scene['name']}\n\n## Required rules\n\n- {scene['rule']}\n")
            scenes.append({"name": scene["name"], "command": rf"\b{re.escape(scene['script'])}\b", "rules": str(path)})
    if rules:
        documents["AGENTS.md"] = "# Workspace\n\n## Rules\n\n" + "".join(rules)
    for path, content in documents.items():
        write(workspace / path, content)
    return scenes


def prepare(root, data, condition):
    workspace = root / "workspace"
    scenes = build_workspace(workspace, data, condition)
    home, runtime = root / "home", root / "runtime"
    venv.EnvBuilder(symlinks=True).create(runtime)
    directories = {
        "HOME": home, "CLAUDE_CONFIG_DIR": home / ".claude", "CODEX_HOME": home / ".codex",
        "XDG_CONFIG_HOME": home / ".config", "XDG_STATE_HOME": home / ".local/state",
        "XDG_CACHE_HOME": home / ".cache", "XDG_DATA_HOME": home / ".local/share", "TMPDIR": root / "tmp",
    }
    for path in directories.values():
        path.mkdir(parents=True, exist_ok=True)
    env = {key: str(path) for key, path in directories.items()}
    for key in ("LANG", "LC_ALL"):
        if key in os.environ:
            env[key] = os.environ[key]
    env["CLAUDE_CODE_SUBPROCESS_ENV_SCRUB"] = "1"
    inherited_path = os.get_exec_path()
    paths = [path for path in inherited_path if os.path.isabs(path) and
             not os.access(Path(path) / "memo-cross", os.X_OK)]
    env["PATH"] = os.pathsep.join([str(runtime / "bin"), *paths])
    if condition != "memocross":
        return env

    source = root / "memo-cross"
    shutil.copytree(REPO / "src/memo_cross", source / "src/memo_cross", ignore=shutil.ignore_patterns("__pycache__"))
    skill = next((path for path in (REPO / "skills/memo-cross", REPO / "skill/memo-cross")
                  if (path / "SKILL.md").is_file()), None)
    if skill is None:
        raise FileNotFoundError("No bundled memo-cross skill in skills/memo-cross or skill/memo-cross")
    shutil.copytree(skill, source / "skill/memo-cross")
    # Let the copied setup command find the skill under either checkout layout.
    (source / "skills").symlink_to("skill", target_is_directory=True)
    site = Path(sysconfig.get_path("purelib", scheme="venv", vars={"base": str(runtime)}))
    write(site / "memo-cross.pth", str(source / "src") + "\n")
    config = root / "memocross.json"
    write(config, json.dumps({
        "language": "en", "hook": {"mode": "layers"}, "scenes": scenes,
        "store": "store", "state_dir": "state", "index_dir": "index",
        "sources": [
            {"type": "project", "name": name, "root": str(workspace / name)} for name in data["projects"]
        ] + [{"type": "markdown", "name": "shared", "root": str(workspace / "shared"), "scope": "global"}],
    }))
    python = runtime / "bin/python"
    launcher = runtime / "bin/memo-cross"
    command = shlex.join([str(python), "-m", "memo_cross", "--config", str(config)])
    write(launcher, f'#!/bin/sh\nexec {command} "$@"\n')
    launcher.chmod(0o700)
    for client in ("claude", "codex"):
        subprocess.run(
            [python, "-m", "memo_cross", "setup", client, "--apply", "--config", config],
            cwd=workspace, env=env, stdout=subprocess.DEVNULL, check=True, timeout=TIMEOUT,
        )
    codex_skill = home / ".agents/skills/memo-cross"
    codex_skill.parent.mkdir(parents=True)
    (directories["CODEX_HOME"] / "skills/memo-cross").rename(codex_skill)
    return env


def check_case(case, project):
    spec = case["check"]
    filename = spec["file"]
    try:
        content = (project / filename).read_text(encoding="utf-8")
        values = [json.loads(line) for line in content.splitlines() if line.strip()] if spec.get("each_line") else [json.loads(content)]
    except FileNotFoundError:
        return False, f"Missing {filename}"
    except (OSError, ValueError):
        return False, f"Cannot read valid JSON from {filename}"
    if not values:
        return False, f"No invocations recorded in {filename}"
    expected = spec["expected"]
    for value in values:
        if not isinstance(value, dict):
            return False, f"Expected an object in {filename}"
        for key, wanted in expected.items():
            if key not in value or type(value[key]) is not type(wanted) or value[key] != wanted:
                return False, f"{filename}: expected {key} = {json.dumps(wanted)}"
    for path, original in case.get("files", {}).items():
        fixture = project.parent / path
        try:
            if fixture.read_text(encoding="utf-8") == original:
                continue
        except (OSError, ValueError):
            pass
        return False, f"Source fixture changed: {path}"
    return True, f"{filename} matches the expected outcome"


def client_metrics(stdout):
    """Read Claude Code and Codex JSONL, or a custom client's benchmark_result event."""
    tokens = cost = None
    tool_ids = set()
    has_tool_events = failed = False
    codex_tools = {"command_execution", "file_change", "mcp_tool_call", "collab_tool_call", "web_search"}
    with stdout.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            kind = event.get("type")
            if kind == "benchmark_result":
                return event.get("tokens"), event.get("cost_usd"), event.get("tool_calls"), False
            if kind == "assistant":
                has_tool_events = True
                tool_ids.update(block["id"] for block in event["message"]["content"]
                                if block.get("type") == "tool_use" and "id" in block)
            if kind in ("item.started", "item.completed") and event["item"].get("type") in codex_tools:
                tool_ids.add(event["item"]["id"])
                has_tool_events = True
            if kind in ("result", "turn.completed"):
                usage = event.get("usage") or {}
                if "input_tokens" in usage and "output_tokens" in usage:
                    tokens = usage["input_tokens"] + usage["output_tokens"]
                    if kind == "result":
                        tokens += usage.get("cache_creation_input_tokens", 0) + usage.get("cache_read_input_tokens", 0)
                cost = event.get("total_cost_usd")
                failed |= event.get("is_error") is True
                has_tool_events |= kind == "turn.completed"
            if kind == "turn.failed":
                failed = True
    return tokens, cost, len(tool_ids) if has_tool_events else None, failed


def run_case(command, data, case, condition, repeat, raw, timeout=TIMEOUT):
    stem = f"{case['id']}-{condition}-{repeat}"
    stdout, stderr = raw / (stem + ".stdout"), raw / (stem + ".stderr")
    with tempfile.TemporaryDirectory(prefix="memocross-compare-") as directory:
        root = Path(directory)
        env = prepare(root, data, condition)
        for key in ("ANTHROPIC_API_KEY", "CODEX_API_KEY"):
            if key in os.environ:
                env[key] = os.environ[key]
        workspace = root / "workspace"
        project = workspace / case["project"]
        prompt = root / "prompt.txt"
        write(prompt, case["prompt"] + "\n")
        argv = [arg.replace("{workspace}", str(workspace)).replace("{prompt_file}", str(prompt)) for arg in command]
        start = time.monotonic()
        with prompt.open("rb") as stdin, stdout.open("wb") as out, stderr.open("wb") as err:
            with subprocess.Popen(argv, cwd=project, env=env, stdin=stdin, stdout=out, stderr=err,
                                  start_new_session=True) as client:
                try:
                    exit_code = client.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    exit_code = None
                finally:
                    # Stop descendants in the client's process group before grading or cleaning up.
                    with suppress(ProcessLookupError):
                        os.killpg(client.pid, signal.SIGKILL)
        elapsed = round(time.monotonic() - start, 3)
        tokens, cost, calls, failed = client_metrics(stdout)
        if exit_code is None:
            passed, reason = False, f"Client exceeded the {timeout}-second time limit"
        elif exit_code or failed:
            passed, reason = False, f"Client failed (exit status {exit_code}; see raw output)"
        else:
            passed, reason = check_case(case, project)
    return {
        "case": case["id"], "type": case["type"], "condition": condition, "repeat": repeat,
        "passed": passed, "reason": reason, "wall_seconds": elapsed,
        "tokens": tokens, "cost_usd": cost, "tool_calls": calls,
        "stdout": f"raw/{stdout.name}", "stderr": f"raw/{stderr.name}",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", required=True, help="client command template (argv, not shell code)")
    parser.add_argument("--conditions", default=",".join(CONDITIONS), help="comma-separated conditions")
    parser.add_argument("--repeats", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True, help="new results directory")
    parser.add_argument("--cases", help="comma-separated case IDs (default: all)")
    args = parser.parse_args(argv)
    data = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    by_id = {case["id"]: case for case in data["cases"]}
    cases = args.cases.split(",") if args.cases is not None else list(by_id)
    conditions = args.conditions.split(",")
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    for option, selected, choices in (("--cases", cases, by_id), ("--conditions", conditions, CONDITIONS)):
        if len(set(selected)) != len(selected) or any(value not in choices for value in selected):
            parser.error(f"{option} must select distinct values from: {', '.join(choices)}")
    try:
        command = shlex.split(args.client)
    except ValueError as exc:
        parser.error(f"invalid --client: {exc}")
    executable = shutil.which(command[0]) if command else None
    if executable is None:
        parser.error("--client must start with an executable command")
    command[0] = os.path.abspath(executable)
    try:
        args.out.mkdir(parents=True)
    except FileExistsError:
        parser.error("--out already exists; choose a new results directory")
    raw = args.out / "raw"
    raw.mkdir()
    with (args.out / "results.jsonl").open("w", encoding="utf-8") as results:
        for repeat in range(1, args.repeats + 1):
            for case_id in cases:
                for condition in conditions:
                    result = run_case(command, data, by_id[case_id], condition, repeat, raw)
                    print(json.dumps(result), file=results, flush=True)
    print(f"Wrote {len(cases) * len(conditions) * args.repeats} runs to {args.out / 'results.jsonl'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
