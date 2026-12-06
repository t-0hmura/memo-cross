"""Attempts on files (record attempt), the failures the index keeps per file, precheck and the warning before a tool call."""

import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest

from helpers import harness_copy
from memo_cross import cli, hook, sources
from memo_cross.core import Memory
from memo_cross.index import RefIndex
from memo_cross.writer import Writer


def write(path, text, mode="w"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode, encoding="utf-8") as f:
        f.write(text)


class AttemptsTest(unittest.TestCase):
    def setUp(self):
        self.root = harness_copy()
        self.work = tempfile.mkdtemp(prefix="memocross_w_")
        self.alpha = os.path.join(self.root, "projects", "alpha")
        self.script = os.path.join(self.alpha, "20261101_trial", "run_irc.sh")
        write(self.script, "#!/bin/sh\n")
        self.cfg = {"store": os.path.join(self.work, "store"), "state_dir": os.path.join(self.work, "state"),
                    "index_dir": os.path.join(self.work, "index"), "language": "ja",
                    "hook": {"mode": "layers"}, "sources": [{"type": "harness", "home": self.root}]}
        self.cfg_path = os.path.join(self.work, "config.json")
        write(self.cfg_path, json.dumps(self.cfg))

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        shutil.rmtree(self.work, ignore_errors=True)

    def memory(self):
        return Memory(self.cfg, self.cfg_path)

    def attempt(self, path, what, outcome):
        return Writer(self.memory()).attempt("alpha", path, what, outcome, session="")

    def index(self):
        ix = RefIndex(self.memory())
        ix.refresh()
        return ix

    def tool(self, name, session="s1", agent=None, cwd=None, **kw):
        h = {"hook_event_name": "PreToolUse", "session_id": session, "cwd": cwd or self.work, "tool_name": name,
             "tool_input": kw}
        if agent:
            h["agent_id"] = agent
        out = hook.Hook(self.memory(), "claude").run(h)
        return json.loads(out)["hookSpecificOutput"].get("additionalContext", "") if out else ""

    def cli(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli.main(["--config", self.cfg_path] + list(args))
        return rc, buf.getvalue()

    def test_an_attempt_is_one_log_heading_read_back_as_an_attempt_on_its_file(self):
        res = self.attempt(self.script, "maxcycles を 200 にした", "failed")
        self.assertEqual(res["written"], ["## %s 試行（失敗）：%s：maxcycles を 200 にした" % (res["written"][0][3:13], self.script)])
        recs = [r for r in sources.log("alpha", os.path.join(self.alpha, "LOG.md")) if r["kind"] == "attempt"]
        self.assertEqual([(r["outcome"], r["files"]) for r in recs], [("failed", [self.script])])
        for bad in (("", "x", "failed"), (self.script, "", "failed"), (self.script, "x", "maybe")):
            with self.assertRaises(Exception):
                self.attempt(*bad)

    def test_an_english_title_and_a_relative_path_are_read_too(self):
        self.assertEqual(sources.attempt("attempt (partial): /a/b.py: raised the cutoff"),
                         ("partial", "/a/b.py", "raised the cutoff"))
        cwd = os.getcwd()
        try:
            os.chdir(os.path.dirname(self.script))
            res = self.attempt("run_irc.sh", "x", "worked")
        finally:
            os.chdir(cwd)
        self.assertIn(self.script, res["written"][0])

    def test_failures_hold_attempts_and_incidents_that_name_the_file_newest_first(self):
        self.attempt(self.script, "maxcycles を 200 にした", "failed")
        self.attempt(self.script, "初期構造を IRC の端にした", "worked")
        write(os.path.join(self.alpha, "LOG.md"), "\n## 2026-01-12 incident：IRC が回らなかった\n"
              "- 問題：20261101_trial/run_irc.sh の walltime が短かった。\n", "a")
        write(os.path.join(self.alpha, "LOG.md"), "\n## 2026-01-11 IRC の手順\n- 20261101_trial/run_irc.sh で流す。\n", "a")
        rows = self.index().failures(self.script)
        self.assertEqual([(k, o) for _, k, o, *_ in rows], [("attempt", "worked"), ("attempt", "failed"), ("incident", "")])
        self.assertEqual(self.index().failures(os.path.join(self.alpha, "other.sh")), [])
        beta = os.path.join(self.root, "projects", "beta", "20261101_trial", "run_irc.sh")   # the same relative path
        self.assertEqual(self.index().failures(beta), [])                                       # in another project
        self.assertEqual([r[1] for r in self.index().failures("/elsewhere/20261101_trial/run_irc.sh")], ["incident"])
        self.assertEqual(rows[2][4], "IRC が回らなかった")                                      # without the prefix

    def test_the_hook_says_a_files_failures_once_per_context_in_one_line(self):
        self.attempt(self.script, "maxcycles を 200 にした", "failed")
        self.attempt(self.script, "trust radius を半分にした", "partial")
        self.index()
        text = self.tool("Edit", file_path=self.script, old_string="a", new_string="b")
        lines = [x for x in text.split("\n") if x.startswith("- " + self.script)]
        self.assertEqual(len(lines), 1)
        self.assertIn("失敗 1・一部成功 1", lines[0])
        self.assertIn("trust radius を半分にした", lines[0])           # the newest first
        self.assertNotIn(self.script, self.tool("Write", file_path=self.script, content="x"))   # once per context
        self.assertIn(self.script, self.tool("Edit", agent="a1", file_path=self.script))       # a subagent's own
        self.assertIn(self.script, self.tool("Bash", session="s2", command="qsub run_irc.sh",
                                             cwd=os.path.dirname(self.script)))                # a command names it

    def test_a_file_with_only_worked_attempts_gets_no_warning(self):
        self.attempt(self.script, "初期構造を IRC の端にした", "worked")
        self.index()
        self.assertNotIn(self.script, self.tool("Edit", file_path=self.script, old_string="a", new_string="b"))

    def test_precheck_lists_every_attempt_and_search_finds_attempts_by_kind(self):
        self.attempt(self.script, "maxcycles を 200 にした", "failed")
        rc, out = self.cli("precheck", self.script, os.path.join(self.alpha, "none.sh"))
        self.assertEqual(rc, 0)
        self.assertIn("失敗：maxcycles を 200 にした", out)
        self.assertIn("none.sh：失敗・incident の記録なし", out)
        rc, out = self.cli("search", "maxcycles", "-k", "attempt", "--json")
        self.assertEqual([r["kind"] for r in json.loads(out)["results"]], ["attempt"])


if __name__ == "__main__":
    unittest.main()
