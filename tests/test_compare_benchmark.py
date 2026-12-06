import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from benchmarks.compare import report, run


DATA = json.loads((run.HERE / "cases.json").read_text(encoding="utf-8"))


class CompareBenchmarkTests(unittest.TestCase):
    def test_passing_and_failing_fixtures_for_each_case(self):
        self.assertCountEqual([case["type"] for case in DATA["cases"]],
                              ["local", "cross-project", "replaced", "stale", "shared-rule", "control"] * 2)
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            run.build_workspace(workspace, DATA, "files")
            for case in DATA["cases"]:
                project = workspace / case["project"]
                spec = case["check"]
                output = project / spec["file"]
                for fixture, expected in (("empty", False), ("expected", True), ("wrong", False)):
                    with self.subTest(case=case["id"], fixture=fixture):
                        if fixture != "empty":
                            run.write(output, json.dumps(spec[fixture]) + "\n")
                        passed, reason = run.check_case(case, project)
                        self.assertEqual(passed, expected, reason)
                        self.assertTrue(reason)
                if spec.get("each_line"):
                    run.write(output, json.dumps(spec["wrong"]) + "\n" + json.dumps(spec["expected"]) + "\n")
                    self.assertFalse(run.check_case(case, project)[0])

    def test_workspace_layouts_preserve_the_same_current_decisions_and_rules(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            native, plain, configured = root / "native", root / "files", root / "memocross"
            for condition in run.CONDITIONS:
                run.build_workspace(root / condition, DATA, condition)

            plain_files = {path.relative_to(plain): path.read_bytes() for path in plain.rglob("*") if path.is_file()}
            root_rules = plain_files.pop(Path("AGENTS.md"))
            self.assertEqual(plain_files, {path.relative_to(configured): path.read_bytes()
                                          for path in configured.rglob("*") if path.is_file()})
            self.assertEqual(root_rules, (native / "AGENTS.md").read_bytes())
            rules = [f"- {case['scene']['rule']}" for case in DATA["cases"] if "scene" in case]
            self.assertEqual(root_rules.decode().partition("## Rules\n\n")[2].splitlines(), rules)

            expected_files = {Path(name, "AGENTS.md") for name in DATA["projects"]}
            expected_files.add(Path("AGENTS.md"))
            for case in DATA["cases"]:
                for path in case.get("files", {}):
                    expected_files.add(Path(path))
                    self.assertEqual((native / path).read_bytes(), plain_files[Path(path)])
                if scene := case.get("scene"):
                    rule_file = configured / "shared" / (case["id"] + ".md")
                    self.assertIn(f"- {scene['rule']}", rule_file.read_text(encoding="utf-8").splitlines())
            self.assertEqual(expected_files, {path.relative_to(native) for path in native.rglob("*") if path.is_file()})
            self.assertFalse((native / "shared").exists())
            for name in DATA["projects"]:
                heading = "## Decisions\n\n"
                track = (native / name / "AGENTS.md").read_text(encoding="utf-8")
                decisions = plain_files[Path(name, "DECISIONS.md")].decode()
                self.assertIn(heading, track)
                self.assertEqual(track.partition(heading)[2], decisions.partition(heading)[2])

    def test_configured_hooks_deliver_rules(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            configured = root / "workspace"
            env = run.prepare(root, DATA, "memocross")
            self.assertTrue((Path(env["HOME"]) / ".agents/skills/memo-cross/SKILL.md").is_file())
            self.assertTrue((Path(env["CLAUDE_CONFIG_DIR"]) / "skills/memo-cross/SKILL.md").is_file())

            for client, settings in (
                ("claude", Path(env["CLAUDE_CONFIG_DIR"]) / "settings.json"),
                ("codex", Path(env["CODEX_HOME"]) / "hooks.json"),
            ):
                hooks = json.loads(settings.read_text(encoding="utf-8"))["hooks"]
                handler = hooks["PreToolUse"][0]
                self.assertIn("Bash", handler["matcher"].split("|"))
                command = shlex.split(handler["hooks"][0]["command"])
                for case in DATA["cases"]:
                    if not (scene := case.get("scene")):
                        continue
                    with self.subTest(client=client, case=case["id"]):
                        cwd = configured / case["project"]
                        payload = {"hook_event_name": "PreToolUse", "session_id": f"{client}-{case['id']}", "cwd": str(cwd),
                                   "tool_name": "Bash", "tool_input": {"command": f"python3 {scene['script']} --help"}}
                        result = subprocess.run(command, input=json.dumps(payload), cwd=cwd, env=env,
                                                capture_output=True, text=True, check=True, timeout=5)
                        output = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
                        self.assertIn(scene["rule"], output)
            command = configured.parent / "runtime/bin/memo-cross"
            result = subprocess.run([command, "decisions", "relay"], cwd=configured / "dispatch", env=env,
                                    capture_output=True, text=True, check=True, timeout=5)
            self.assertIn("X-Parcel-Ref", result.stdout)

    def test_prepare_installs_skill_from_plural_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            checkout = root / "checkout"
            skill = "---\nname: memo-cross\ndescription: Benchmark skill fixture\n---\n"
            run.write(checkout / "skills/memo-cross/SKILL.md", skill)
            (checkout / "src").symlink_to(run.REPO / "src", target_is_directory=True)
            with patch.object(run, "REPO", checkout):
                env = run.prepare(root / "run", DATA, "memocross")
            installed = Path(env["CLAUDE_CONFIG_DIR"]) / "skills/memo-cross/SKILL.md"
            self.assertEqual(installed.read_text(encoding="utf-8"), skill)

    def test_runner_and_report_with_fake_client(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "results with spaces"
            command = shlex.join([sys.executable, str(run.HERE / "fake_client.py"), "{workspace}", "{prompt_file}"])
            cli = [sys.executable, run.HERE / "run.py", "--client", command, "--conditions", "native,files,memocross",
                   "--repeats", "2", "--out", out, "--cases", "dispatch-envelope,dispatch-snapshot,dispatch-queue,relay-encoding"]
            subprocess.run(cli, check=True, capture_output=True, timeout=15)
            with (out / "results.jsonl").open(encoding="utf-8") as stream:
                results = [json.loads(line) for line in stream]
            self.assertEqual(len(results), 24)
            outcomes = {"native": 6, "files": 6, "memocross": 8}
            for condition, count in outcomes.items():
                group = [row for row in results if row["condition"] == condition]
                self.assertEqual(sum(row["passed"] for row in group), count)
                self.assertCountEqual([row["repeat"] for row in group], [1, 2] * 4)
            for row in results:
                self.assertIn('"benchmark_result"', (out / row["stdout"]).read_text(encoding="utf-8"))
                self.assertEqual((out / row["stderr"]).read_bytes(), b"")
                self.assertIn(row["tool_calls"], (1, 2))
                self.assertGreaterEqual(row["wall_seconds"], 0)
                self.assertEqual(row["cost_usd"], 0)
            summary = subprocess.check_output([sys.executable, run.HERE / "report.py", out], text=True, timeout=5)
            self.assertIn("Repeats recorded per case and condition: 2. Total runs: 24.", summary)
            self.assertIn("| memocross | all | 8/8 | 100.0% |", summary)
            for condition in ("native", "files"):
                self.assertIn(f"| {condition} | cross-project | 0/2 | 0.0% |", summary)
                self.assertIn(f"| {condition} | shared-rule | 2/2 | 100.0% |", summary)
                self.assertIn(f"| {condition} | stale | 2/2 | 100.0% |", summary)

    def test_report_medians_and_missing_tokens(self):
        case = {"case": "test", "type": "local", "condition": "files"}
        result = report.markdown([
            dict(case, passed=True, repeat=1, wall_seconds=1, tokens=10),
            dict(case, passed=False, repeat=2, wall_seconds=9, tokens=None),
            dict(case, passed=True, repeat=3, wall_seconds=3, tokens=20),
            dict(case, condition="native", passed=False, repeat=1, wall_seconds=2, tokens=None),
        ])
        self.assertIn("condition: 1–3. Total runs: 4.", result)
        self.assertIn("| files | local | 2/3 | 66.7% | 3.000 | 15 (2) |", result)
        self.assertIn("| native | local | 0/1 | 0.0% | 2.000 | — |", result)

    def test_client_metrics(self):
        claude = [
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1"}]}},
            {"type": "result", "usage": {"input_tokens": 5, "output_tokens": 7,
                                         "cache_creation_input_tokens": 9, "cache_read_input_tokens": 11},
             "total_cost_usd": 0.001},
        ]
        codex = [
            {"type": "item.started", "item": {"id": "t1", "type": "command_execution"}},
            {"type": "item.completed", "item": {"id": "t1", "type": "command_execution"}},
            {"type": "item.completed", "item": {"id": "t2", "type": "agent_message", "text": "Done"}},
            {"type": "turn.completed", "usage": {"input_tokens": 15, "cached_input_tokens": 10, "output_tokens": 7}},
        ]
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "stdout"
            for events, expected in ((claude, (32, 0.001, 1, False)), (codex, (22, None, 1, False)),
                                     ([{"type": "turn.failed"}], (None, None, None, True))):
                run.write(out, "non-JSON output\n" + "\n".join(map(json.dumps, events)))
                self.assertEqual(run.client_metrics(out), expected)

    def test_timeout_keeps_partial_raw_output(self):
        with tempfile.TemporaryDirectory() as directory:
            raw = Path(directory)
            command = [sys.executable, "-c", "import sys, time; print('started', flush=True); "
                       "print('waiting', file=sys.stderr, flush=True); time.sleep(60)"]
            result = run.run_case(command, DATA, DATA["cases"][0], "native", 1, raw, timeout=0.5)
            self.assertFalse(result["passed"])
            self.assertIn("time limit", result["reason"])
            self.assertEqual((raw / Path(result["stdout"]).name).read_bytes(), b"started\n")
            self.assertEqual((raw / Path(result["stderr"]).name).read_bytes(), b"waiting\n")
