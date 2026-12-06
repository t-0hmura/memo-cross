import io
import json
import os
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

from helpers import harness_copy
from memo_cross import hook, nightly, store
from memo_cross.cli import main
from memo_cross.core import Memory
from memo_cross.usage import usage


class UsageTest(unittest.TestCase):
    def setUp(self):
        root = harness_copy()
        self.addCleanup(shutil.rmtree, root)
        self.alpha = os.path.join(root, "projects", "alpha")
        work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.state = work / "state"
        self.enterContext(mock.patch.dict(os.environ, MEMO_CROSS_USAGE_SPOOL=str(work / "local")))
        config = {"store": str(work / "store"), "state_dir": str(self.state), "language": "ja",
                  "sources": [{"type": "harness", "home": root}]}
        self.config = work / "config.json"
        self.config.write_text(json.dumps(config), encoding="utf-8")
        self.m = Memory(config_path=str(self.config))

    def test_local_append_does_not_open_shared_files_or_sync(self):
        with mock.patch.object(store.os, "fsync", side_effect=AssertionError("fsync during local append")):
            self.assertTrue(store.append_usage(self.state, {"event": "used", "ids": ["alpha:S1"]}))
        self.assertFalse(self.state.exists())
        lines = list(store.spooled_usage(self.state))
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])["ids"], ["alpha:S1"])

    def test_recall_and_hook_exposures_and_marked_outcomes(self):
        for i in range(5):
            self.m.recall("alpha")
            event = {"hook_event_name": "UserPromptSubmit", "prompt": "alpha qsub",
                     "cwd": self.alpha, "session_id": str(i)}
            hook.main("codex", self.m, io.BytesIO(json.dumps(event).encode()), io.BytesIO())
        for _ in range(3):
            self.m.mark_used("alpha:S1", "not_applicable")
        self.m.mark_used("alpha:S2", "verified")
        self.m.mark_used("global:skill:jobs:must:1", "applied")
        out = usage(self.m)
        self.assertIn("- 表示したが未使用：alpha:S1（10 回）", out)
        self.assertIn("- 表示したが未使用：alpha:D2（5 回）", out)
        self.assertIn("- 条件の見直し：alpha:S1（該当なし 3 回）", out)
        self.assertFalse(any("alpha:S2" in row or "global:skill:jobs:must:1" in row for row in out), out)
        self.assertTrue(list(store.spooled_usage(self.state)))
        self.assertEqual(list(self.state.glob("usage-*.jsonl")), [])
        shown = nightly.nightly(self.m, rotate=False, catalog=False)[-1]
        self.assertEqual(shown, ("usage", out, ""))
        self.assertEqual(list(store.spooled_usage(self.state)), [])
        self.assertEqual(len(list(self.state.glob("usage-*.jsonl"))), 1)

    def test_size_threshold_exports_without_waiting_for_shared_write(self):
        entered, release = threading.Event(), threading.Event()
        append = store.locked_append

        def slow_append(*args, **kwargs):
            entered.set()
            if not release.wait(5):
                raise TimeoutError("test still holding shared write")
            return append(*args, **kwargs)

        with mock.patch.object(store, "USAGE_BATCH_BYTES", 1), mock.patch.object(store, "locked_append", slow_append):
            try:
                self.assertTrue(self.m.mark_used("alpha:S1", "not_applicable")["logged"])
                self.assertTrue(entered.wait(3))
                self.assertTrue(self.m.mark_used("alpha:S1", "not_applicable")["logged"])
                self.assertTrue(self.m.mark_used("alpha:S1", "not_applicable")["logged"])
                self.assertEqual(list(self.state.glob("usage-*.jsonl")), [])
                self.assertEqual(len(list(store.spooled_usage(self.state))), 3)
                self.assertEqual(usage(self.m), ["- 条件の見直し：alpha:S1（該当なし 3 回）"])
            finally:
                release.set()
            until = time.monotonic() + 3
            while list(store.spooled_usage(self.state)) and time.monotonic() < until:
                time.sleep(0.01)
        self.assertEqual(list(store.spooled_usage(self.state)), [])
        self.assertEqual(usage(self.m), ["- 条件の見直し：alpha:S1（該当なし 3 回）"])

    def test_nightly_counts_pending_rows_after_a_partial_export_and_retries(self):
        for _ in range(3):
            self.m.mark_used("alpha:S1", "not_applicable")
        append = store.locked_append

        def partial_append(path, text, **kwargs):
            append(path, text.splitlines(keepends=True)[0] + '{"partial', **kwargs)
            raise OSError("test interrupted shared write")

        expected = ("usage", ["- 条件の見直し：alpha:S1（該当なし 3 回）"], "")
        with mock.patch.object(store, "locked_append", partial_append):
            sections = nightly.nightly(self.m, rotate=False, catalog=False)
        self.assertEqual(sections[-2][0], "usage spool")
        self.assertEqual(sections[-2][2], "OSError: test interrupted shared write")
        self.assertEqual(sections[-1], expected)
        self.assertEqual(len(list(store.spooled_usage(self.state))), 3)
        self.assertEqual(nightly.nightly(self.m, rotate=False, catalog=False)[-1], expected)
        self.assertEqual(list(store.spooled_usage(self.state)), [])

    def test_scene_delivery_uses_the_markable_record_id(self):
        for i in range(5):
            event = {"hook_event_name": "PreToolUse", "tool_name": "exec_command",
                     "tool_input": {"command": "qsub file.pbs"}, "session_id": str(i)}
            hook.main("codex", self.m, io.BytesIO(json.dumps(event).encode()), io.BytesIO())
        self.assertEqual(usage(self.m), ["- 表示したが未使用：global:skill:jobs:must:1（5 回）"])
        self.m.mark_used("global:skill:jobs:must:1", "verified")
        self.assertEqual(usage(self.m), [])

    def test_promotion_requires_two_distinct_projects_and_a_proposed_rule(self):
        for kind, stage in [("rule", "trial"), ("rule", "candidate"), ("rule", "active"), ("note", "candidate")]:
            rid = self.m.record("", kind, "title for " + stage, "body")["id"]
            if stage != "candidate":
                revision = self.m.read([rid])["records"][0]["revision"]
                self.m.store.review(rid, stage, "global", revision, "review")
            self.m.mark_used(rid, "applied", project="alpha")
            self.m.mark_used(rid, "applied", project="al")
            self.m.mark_used(rid, "applied")       # old callers don't supply a project
            with self.subTest(kind=kind, stage=stage):
                self.assertFalse(any(rid in row for row in usage(self.m)))
                self.m.mark_used(rid, "applied", project="beta")
                self.assertEqual(any(rid in row for row in usage(self.m)), kind == "rule" and stage != "active")

    def test_window_merges_hosts_ignores_invalid_rows_and_search_or_read(self):
        now = datetime.now(timezone.utc)
        self.state.mkdir()
        row = {"time": (now - timedelta(days=2)).astimezone(timezone(timedelta(hours=9))).isoformat(),
               "event": "shown", "tool": "recall", "ids": ["alpha:S1", "alpha:S1"]}
        (self.state / "usage-host1.jsonl").write_text((json.dumps(row) + "\n") * 2, encoding="utf-8")
        other = [row] * 3 + [
            dict(row, time=(now + timedelta(days=2)).isoformat()),
            dict(row, time="bad"),
            dict(row, event="used", outcome="verified", time=(now - timedelta(days=31)).isoformat()),
            dict(row, tool=None, ids=["alpha:S2"]),
            dict(row, event="fetched", ids=["alpha:S2"]),
        ]
        (self.state / "usage-host2.jsonl").write_text(
            "[]\n" + "\n".join(map(json.dumps, other)) + "\n{partial", encoding="utf-8")
        self.assertEqual(usage(self.m, now=now), ["- 表示したが未使用：alpha:S1（5 回）"])
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["--config", str(self.config), "usage", "--days", "1"]), 0)
        self.assertIn("memo-cross usage（直近 1 日）\n## 使用：0\n", out.getvalue())
