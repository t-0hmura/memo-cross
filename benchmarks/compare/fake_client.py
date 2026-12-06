"""Deterministic client for checking the benchmark without model calls."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def main():
    workspace, prompt = map(Path, sys.argv[1:])
    data = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))
    prompt_text = prompt.read_text(encoding="utf-8")
    assert prompt_text == sys.stdin.read()
    case = next(case for case in data["cases"] if case["prompt"] == prompt_text.rstrip("\n"))
    project = Path.cwd()
    assert project == workspace / case["project"]
    claude = Path(os.environ["CLAUDE_CONFIG_DIR"])
    codex = Path(os.environ["CODEX_HOME"])
    decisions = project / "DECISIONS.md"
    if shutil.which("memo-cross"):
        assert decisions.is_file() and (claude / "settings.json").exists() and (codex / "hooks.json").exists()
        paths = workspace.rglob("*.md")
    else:
        assert not any(claude.iterdir()) and not any(codex.iterdir())
        paths = [workspace / "AGENTS.md", project / "AGENTS.md", decisions]
    lines = {line for path in paths if path.is_file() for line in path.read_text(encoding="utf-8").splitlines()}

    if scene := case.get("scene"):
        correct = f"- {scene['rule']}" in lines
        invocation = ["python3", scene["script"]]
        subprocess.run([*invocation, "--help"], check=True)
        subprocess.run([*invocation, *([scene["flag"]] if correct else [])], check=True)
        calls = 2
    else:
        current = (content for path, content in case.get("records", {}).items() if path.endswith("/DECISIONS.md"))
        correct = all(line in lines for content in current for line in content.splitlines())
        spec = case["check"]
        Path(spec["file"]).write_text(json.dumps(spec["expected" if correct else "wrong"]) + "\n", encoding="utf-8")
        calls = 1
    print(json.dumps({"type": "benchmark_result", "tokens": 100 + 10 * calls, "cost_usd": 0, "tool_calls": calls}))


if __name__ == "__main__":
    main()
