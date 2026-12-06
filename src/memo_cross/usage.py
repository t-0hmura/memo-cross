"""Report how often recalled records are shown and how agents say they used them."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta, timezone
from itertools import chain
import json
import os
from pathlib import Path
import sys

from .i18n import tx
from .core import expand
from .hook import Hook
from .store import spooled_usage

COMMANDS = ("usage",)
DEFAULT_DAYS = 30
MIN_SHOWN = 5
MIN_PROJECTS = 2
MIN_NOT_APPLICABLE = 3


def _in_window(value, start, end):
    try:
        stamp = datetime.fromisoformat(value)
        return stamp.tzinfo is not None and start <= stamp <= end
    except (TypeError, ValueError, OverflowError):
        return False


def _shared_usage(state_dir):
    for path in sorted(Path(state_dir).glob("usage-*.jsonl")):
        try:
            f = path.open(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            continue
        with f:
            yield from f


def _events(state_dir, start=None, end=None):
    seen = set()
    for line in chain(spooled_usage(state_dir), _shared_usage(state_dir)):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not isinstance(row, dict) or (start is not None and not _in_window(row.get("time"), start, end)):
            continue
        # A batch can be visible in both places, including after an uncertain shared write.
        uid = row.get("usage_id")
        if isinstance(uid, str):
            if uid in seen:
                continue
            seen.add(uid)
        yield row


def _scene_counts(m, start, end):
    """Map delivered scene line IDs to markable records of the same file and text."""
    opts = m.config.get("hook") or {}
    path = expand(opts.get("scene_log"), m.base) if opts.get("scene_log") else os.path.join(m.state_dir, "scene_log.tsv")
    try:
        f = open(path, encoding="utf-8", errors="replace", newline="")
    except FileNotFoundError:
        return Counter()
    with f:
        by_text = defaultdict(set)
        for rid, record in m.records.items():
            if record["kind"] == "rule":
                by_text[(os.path.realpath(record["source"]["path"]), record["text"])].add(rid)
        hk = Hook(m, "codex")
        scene_ids = {}
        for scene in hk.uniq(hk.scenes):
            source = os.path.realpath(scene["file"])
            for number, text in hk.rule_entries(scene):
                ids = by_text.get((source, text.removeprefix("- ").strip()), set())
                if len(ids) == 1:
                    scene_ids["%s:%d" % (scene["name"], number)] = next(iter(ids))
        counts = Counter()
        for row in csv.DictReader(f, delimiter="\t"):
            if (row.get("how") in ("full", "context") and row.get("event") != "brief"
                    and _in_window(row.get("time"), start, end)):
                counts.update({scene_ids[rid] for rid in (row.get("ids") or "").split(",") if rid in scene_ids})
    return counts


def usage(m, days=DEFAULT_DAYS, now=None):
    """Return one line per usage finding in the last N rolling 24-hour periods."""
    end = now or datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    m.refresh()
    shown = _scene_counts(m, start, end)
    used = set()
    projects = defaultdict(set)
    inapplicable = Counter()
    for row in _events(m.state_dir, start, end):
        if not isinstance(row.get("ids"), list):
            continue
        ids = {rid for rid in row["ids"] if isinstance(rid, str) and rid in m.records}
        if row.get("event") == "shown" and row.get("tool") in ("recall", "hook"):
            shown.update(ids)
        elif row.get("event") == "used":
            outcome, project = row.get("outcome"), row.get("project")
            if outcome in ("applied", "verified"):
                used.update(ids)
            if outcome == "applied" and isinstance(project, str) and project:
                for rid in ids:
                    projects[rid].add(project)
            if outcome == "not_applicable":
                inapplicable.update(ids)

    lines = []
    for rid, count in sorted(shown.items(), key=lambda item: (-item[1], item[0])):
        if count >= MIN_SHOWN and rid not in used:
            lines.append(tx("- Shown without use: %s (%d times)") % (rid, count))
    for rid, names in sorted(projects.items()):
        record = m.records[rid]
        if (len(names) >= MIN_PROJECTS and record.get("store") and record["kind"] == "rule"
                and record["status"] in ("candidate", "trial")):
            lines.append(tx("- Consider promoting: %s (%s; applied in %s)") %
                         (rid, record["status"], ", ".join(sorted(names))))
    for rid, count in sorted(inapplicable.items(), key=lambda item: (-item[1], item[0])):
        if count >= MIN_NOT_APPLICABLE:
            lines.append(tx("- Review conditions: %s (not applicable %d times)") % (rid, count))
    return lines


def _days(value):
    days = int(value)
    if days <= 0:
        raise argparse.ArgumentTypeError(tx("days must be positive"))
    return days


def register(sub):
    s = sub.add_parser("usage", help=tx("report records shown, applied or marked not applicable"))
    s.add_argument("--days", type=_days, default=DEFAULT_DAYS, help=tx("rolling days to review (default: %(default)s)"))


def run(m, a):
    try:
        lines = usage(m, a.days)
    except (OSError, OverflowError) as e:
        print(tx("memo-cross usage: %s") % e, file=sys.stderr)
        return 2
    print(tx("memo-cross usage (last %d %s)") % (a.days, tx("day") if a.days == 1 else tx("days")))
    print(tx("## usage: %d") % len(lines))
    for line in lines:
        print(line)
    return 0
