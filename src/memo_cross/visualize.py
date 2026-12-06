"""memo-cross visualize: one self-contained HTML file with three views of the projects' records (all projects, one
project's timeline and a file map), read from each project's own files (AGENTS.md, DECISIONS.md, LOG.md, log/).

The page is adapted from projectmem's visualization (src/projectmem/commands/dashboard.py for the view of all
projects, and the Timeline "spine" and Project Map "flow" of src/projectmem/commands/visualize.py;
https://github.com/riponcm/projectmem), used under the MIT License:

    MIT License

    Copyright (c) 2026 projectmem contributors

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is
    furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all
    copies or substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
    SOFTWARE.

projectmem's savings estimate, grades, show-off scenes, share and update buttons are not part of this page. The page
loads nothing from the network: its styles and scripts are inline and it draws its charts without a library.
"""

import datetime
import html
import json
import os
import pathlib
import re
import sys
import webbrowser

from . import sources
from .core import MemoryError_, expand
from .i18n import tx
from .words import EN, JA

COMMANDS = ("visualize",)
WEEKS, MONTHS, RECENT_DAYS = 32, 12, 30
TITLE_MAX, EXCERPT_MAX = 300, 200
HOT_FAILURES = 3                # a file with this many failed attempts and incidents is drawn in red (projectmem's 3)
INCIDENT_PREFIX = re.compile(r"^incident(?:\s*\(minor\)|（軽微）)?\s*[:：]\s*", re.I)
MINOR = re.compile(r"^incident\s*(?:\(minor\)|（軽微）)", re.I)
NUMBERED = re.compile(r"^\s*(\d+)\.\s+(.*)$")
EXTENSION = re.compile(r"\.\w{1,8}$")
DOI = re.compile(r"^10\.\d{4,9}/")
SESSION_LINE = re.compile(r"^(?:- )?session\s*[:：]", re.I)
# the chip a file's entry counts toward on the file map
GROUP = {"decision": "decision", "rejection": "decision", "constraint": "decision", "log": "log", "done": "log",
         "incident": "incident", "minor": "incident"}


def register(sub):
    s = sub.add_parser("visualize", help=tx("write one HTML file with three views of the projects' records: all projects, "
                                            "a project's timeline and a file map"))
    s.add_argument("-p", "--project", help=tx("only this project (the page opens at its timeline)"))
    s.add_argument("-o", "--output", help=tx("the HTML file to write (default <state_dir>/visualize.html)"))
    s.add_argument("--open", action="store_true", help=tx("open the written file in a web browser"))


def run(m, a):
    try:
        data = build(m, a.project)
    except MemoryError_ as e:
        print(tx("memo-cross: %s") % e, file=sys.stderr)
        return 2
    out = expand(a.output) if a.output else os.path.join(m.state_dir, "visualize.html")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp = "%s.tmp.%d" % (out, os.getpid())
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(render(data))
    os.replace(tmp, out)
    print(tx("memo-cross: wrote %s (%d projects)") % (out, len(data["projects"])))
    if a.open:
        webbrowser.open(pathlib.Path(out).as_uri())
    return 0


# --- data -------------------------------------------------------------------------------------------

def build(m, project=None, today=None):
    """The page's data: every configured project (or only ``project``) with its counts, its dated entries newest first
    and the files its entries name."""
    from .checks import local_today
    m.projects_only()
    names = sorted(m.projects)
    if project:
        names = [m.resolve(project)]
    today = today or local_today(m)
    v = m.words
    projects = [_project(m, n, m.projects[n], v, today) for n in names]
    return {
        "language": v.language,
        "locale": "ja-JP" if v.language == "ja" else "en-US",
        "today": today.isoformat(),
        "config": m.config_path or "",
        # the sidebar starts at the project with the latest entry (the first card of the view of all projects)
        "start": {"view": "timeline" if project else "projects",
                  "project": min(projects, key=lambda p: (_neg_date(p["last"]), p["name"]))["name"] if projects else ""},
        "words": _words(v),
        "months": _months(projects, today, v),
        "band_axis": _band_axis(today, v),
        "projects": projects,
    }


def _neg_date(day):
    """A key that sorts later dates first ("" last)."""
    return -datetime.date.fromisoformat(day).toordinal() if day else 0


def _words(v):
    out = {k: val for k, val in v._values.items() if k.startswith("viz_")}
    out["status"] = {s: getattr(v, "state_" + s) for s in ("superseded", "corrected", "retracted", "retired")}
    out["outcomes"] = dict(v.attempt_outcomes)
    return out


def _clip(text, n):
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[:n - 1].rstrip() + "…"


def _excerpt(body):
    """The first line of an entry's body that says something (not its session line), without a list mark."""
    for line in body.split("\n"):
        s = line.strip()
        if not s or SESSION_LINE.match(s):
            continue
        return _clip(re.sub(r"^[-*] ", "", s), EXCERPT_MAX)
    return ""


def _done_prefixes(v):
    return {x.done_title.split("%s")[0] for x in (v, EN, JA)}


def _file_key(path, roots):
    """A file an entry names, as the page shows it: relative to the project's root when it is inside it, with ~ for the
    home directory otherwise.  None for the root itself."""
    p = path.rstrip(".:")
    if p.startswith("~"):
        p = os.path.expanduser(p)
    if os.path.isabs(p):
        p = os.path.normpath(p)
        for r in roots:
            if p == r:
                return None
            if p.startswith(r + "/"):
                return p[len(r) + 1:]
        home = os.path.expanduser("~")
        return "~" + p[len(home):] if p.startswith(home + "/") else p
    while p.startswith("./"):
        p = p[2:]
    return os.path.normpath(p) if p else None


def _project(m, name, p, v, today):
    root, rd = p["root"], p["records"]
    excluded = {}

    def hidden(path):
        if path not in excluded:
            excluded[path] = m._excluded(path)
        return excluded[path]

    recs = [r for r in sources.project_records(name, root, v, rd) if not hidden(r["source"]["path"])]
    done = _done_prefixes(v)
    counts = {"decisions": 0, "rejections": 0, "constraints": 0, "log": 0, "incidents": 0, "attempts": 0, "todos": 0,
              "recent": 0}
    rows = []
    for r in recs:
        kind, title, text, path = r["kind"], r["title"], r["text"], r["source"]["path"]
        if kind == "todo":
            counts["todos"] += sum(1 for line in text.split("\n") if NUMBERED.match(line))
            continue
        if kind == "constraint":
            if not re.search(r":S\d+$", r["id"]):
                continue
            counts["constraints"] += 1
        if kind not in ("decision", "rejection", "constraint", "log", "incident", "attempt") or not r["date"]:
            continue
        e = {"k": kind, "d": r["date"]}
        # the files an entry names: paths with an extension (a directory or a DOI is not a file on the map)
        named = [x for x in sources.paths_in(title + "\n" + text)
                 if EXTENSION.search(os.path.basename(x)) and not DOI.match(x)]
        if kind in ("decision", "rejection", "constraint"):
            e["t"] = _clip(text, TITLE_MAX)
            if kind != "rejection":
                e["n"] = r["id"].rsplit(":", 1)[1]
            if kind == "decision":
                counts["decisions"] += r["status"] == "active"
            elif kind == "rejection":
                counts["rejections"] += 1
        elif kind == "attempt":
            outcome, file, what = sources.attempt(title)
            e.update(o=outcome, t=_clip(what, TITLE_MAX), x=_clip(file, EXCERPT_MAX))
            named = [file] + [x for x in named if x != file]
            counts["attempts"] += 1
        elif kind == "incident":
            e["k"] = "minor" if MINOR.match(title) else "incident"
            e["t"] = _clip(INCIDENT_PREFIX.sub("", title) or title, TITLE_MAX)
            e["x"] = _excerpt(text)
            counts["incidents"] += 1
        elif any(title.startswith(x) for x in done):
            first = next((line.strip() for line in text.split("\n") if line.strip()), "")
            n = NUMBERED.match(first)
            e.update(k="done", t=_clip(n.group(2) if n else first or title, TITLE_MAX))
            counts["log"] += 1
        else:
            e.update(t=_clip(title, TITLE_MAX), x=_excerpt(text))
            counts["log"] += 1
        if r["status"] not in ("active", "pending"):      # a pending decision says so in its own text
            e["s"] = r["status"]
        base = root if os.path.basename(path) == "AGENTS.md" else rd
        rel = os.path.relpath(path, base) if path.startswith(base.rstrip("/") + "/") else path
        e["src"] = "%s:%d" % (rel, r["source"]["line"])
        e["_named"] = named
        # LOG files hold the newest entry on top; DECISIONS.md adds new lines at the bottom
        e["_order"] = (r["date"], 0 if kind in ("decision", "rejection", "constraint") else 1,
                       r["source"]["line"] if kind in ("decision", "rejection", "constraint") else -r["source"]["line"])
        rows.append(e)
    rows.sort(key=lambda e: e["_order"], reverse=True)

    roots = sorted({os.path.normpath(root), os.path.realpath(root)}, key=len, reverse=True)
    files, weeks = {}, [0] * WEEKS
    for i, e in enumerate(rows):
        days = (today - datetime.date.fromisoformat(e["d"])).days
        if 0 <= days < WEEKS * 7:
            weeks[WEEKS - 1 - days // 7] += 1
        counts["recent"] += 0 <= days < RECENT_DAYS
        group = e.get("o") or GROUP[e["k"]]
        for named in e.pop("_named"):
            key = _file_key(named, roots)
            if not key:
                continue
            f = files.setdefault(key, {"p": key, "dir": os.path.dirname(key), "name": os.path.basename(key), "e": [],
                                       "c": {}})
            if i not in f["e"]:
                f["e"].append(i)
                f["c"][group] = f["c"].get(group, 0) + 1
        del e["_order"]
    for f in files.values():
        c = f["c"]
        f["rank"] = (c.get("failed", 0) + c.get("partial", 0) + c.get("incident", 0)) * 100 + len(f["e"])
        f["hot"] = c.get("failed", 0) + c.get("incident", 0) >= HOT_FAILURES
    return {"name": name, "root": root, "counts": counts, "last": rows[0]["d"] if rows else "", "weeks": weeks,
            "entries": rows, "files": sorted(files.values(), key=lambda f: (-f["rank"], f["p"]))}


def _months(projects, today, v):
    keys = []
    y, mo = today.year, today.month
    for _ in range(MONTHS):
        keys.append((y, mo))
        y, mo = (y, mo - 1) if mo > 1 else (y - 1, 12)
    keys.reverse()
    counts = dict.fromkeys(keys, 0)
    for p in projects:
        for e in p["entries"]:
            k = (int(e["d"][:4]), int(e["d"][5:7]))
            if k in counts:
                counts[k] += 1
    return {"labels": [v.viz_months[mo - 1] for _, mo in keys], "values": [counts[k] for k in keys]}


def _band_axis(today, v):
    """[week index, month] where a month starts among the weekly cells of the activity band; a label within three
    cells of the next one is left out so that the two do not run into each other."""
    out, last = [], None
    for i in range(WEEKS):
        start = today - datetime.timedelta(days=(WEEKS - 1 - i) * 7 + 6)
        if start.month != last:
            if out and i - out[-1][0] < 3:
                out.pop()
            out.append([i, v.viz_months[start.month - 1]])
            last = start.month
    return out


# --- page -------------------------------------------------------------------------------------------

def json_for_script(value):
    """JSON for embedding inside an HTML <script> tag (from projectmem): "<", ">" and "&" are escaped as \\uXXXX so that
    text containing "</script>" cannot close the tag, and U+2028/U+2029 are escaped for JavaScript."""
    return (json.dumps(value, ensure_ascii=False)
            .replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def render(data):
    return (TEMPLATE.replace("{{LANG}}", data["language"])
            .replace("{{TITLE}}", html.escape(data["words"]["viz_page_title"]))
            .replace("{{DATA}}", json_for_script(data)))


TEMPLATE = r"""<!DOCTYPE html>
<!--
Written by memo-cross visualize. The layout, styles and scripts of this page are adapted from projectmem's
visualization (https://github.com/riponcm/projectmem):

MIT License

Copyright (c) 2026 projectmem contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
-->
<html lang="{{LANG}}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{TITLE}}</title>
<style>
/* Layout: projectmem's navy sidebar (views, project, its counts) beside one main column per view. */
:root {
  --bg: #EEF2F7; --surface: #FFFFFF; --surface2: #F3F6FA;
  --line: rgba(16, 36, 62, .10); --line2: rgba(16, 36, 62, .20);
  --text: #13233A; --text2: #4C5D75; --text3: #66778F;
  --side: #0B2A4A; --side2: #143A62; --side-text: #C9D8EB; --side-muted: #94ABC7;
  --accent: #1F6FEB; --accent-soft: rgba(31, 111, 235, .10);
  --red: #CF4527; --amber: #B7791F; --green: #12866F; --gray: #7A889C;
  --pill: #0B2A4A; --pill-text: #FFFFFF;
  --band0: #E3E9F2; --band: 31, 111, 235;
  --scrim: rgba(10, 20, 35, .45);
  --font: system-ui, -apple-system, "Segoe UI", "Hiragino Sans", "Hiragino Kaku Gothic ProN", "Noto Sans CJK JP",
          "Noto Sans JP", "Yu Gothic UI", Meiryo, sans-serif;
  --mono: ui-monospace, SFMono-Regular, "Cascadia Mono", Menlo, Consolas, "Noto Sans Mono CJK JP", monospace;
  color-scheme: light;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #0F1724; --surface: #162133; --surface2: #1C293D;
    --line: rgba(214, 226, 242, .10); --line2: rgba(214, 226, 242, .20);
    --text: #E5ECF6; --text2: #AEBBCD; --text3: #8E9DB2;
    --side: #0A1320; --side2: #1A2B42; --side-text: #C9D5E6; --side-muted: #8E9FB6;
    --accent: #6AA3FF; --accent-soft: rgba(106, 163, 255, .14);
    --red: #F0785C; --amber: #E0A84A; --green: #3FC29F; --gray: #8C9AAE;
    --pill: #2A3C57; --pill-text: #F1F5FB;
    --band0: #1F2C40; --band: 106, 163, 255;
    --scrim: rgba(0, 0, 0, .6);
    color-scheme: dark;
  }
}
:root[data-theme="dark"] {
  --bg: #0F1724; --surface: #162133; --surface2: #1C293D;
  --line: rgba(214, 226, 242, .10); --line2: rgba(214, 226, 242, .20);
  --text: #E5ECF6; --text2: #AEBBCD; --text3: #8E9DB2;
  --side: #0A1320; --side2: #1A2B42; --side-text: #C9D5E6; --side-muted: #8E9FB6;
  --accent: #6AA3FF; --accent-soft: rgba(106, 163, 255, .14);
  --red: #F0785C; --amber: #E0A84A; --green: #3FC29F; --gray: #8C9AAE;
  --pill: #2A3C57; --pill-text: #F1F5FB;
  --band0: #1F2C40; --band: 106, 163, 255;
  --scrim: rgba(0, 0, 0, .6);
  color-scheme: dark;
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); font: 14px/1.5 var(--font); -webkit-font-smoothing: antialiased; }
button, select { font: inherit; }
a { color: inherit; }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
[hidden] { display: none !important; }
.mono { font-family: var(--mono); }

/* sidebar */
.app { display: flex; min-height: 100vh; }
.side-col { width: 240px; flex: 0 0 240px; background: var(--side); }
.side { position: sticky; top: 0; height: 100vh; overflow-y: auto; color: var(--side-text); padding: 20px 16px; display: flex; flex-direction: column; }
.brand { font-size: 18px; font-weight: 600; color: #fff; padding: 0 8px 12px; }
.navlbl { font-size: 12px; font-weight: 500; color: var(--side-muted); margin: 16px 8px 8px; }
.nav { display: flex; align-items: center; gap: 10px; width: 100%; height: 36px; padding: 0 10px; margin-bottom: 4px; border: 0;
       border-radius: 8px; background: transparent; color: var(--side-text); cursor: pointer; text-align: left;
       transition: background-color .15s, color .15s; }
.nav:hover { background: rgba(255, 255, 255, .06); color: #fff; }
.nav[aria-current="page"] { background: var(--side2); color: #fff; font-weight: 500; box-shadow: inset 0 0 0 1px rgba(255, 255, 255, .08); }
.nic { width: 16px; height: 16px; flex: 0 0 16px; fill: none; stroke: currentColor; stroke-width: 1.5; stroke-linecap: round; stroke-linejoin: round; }
.pick { width: 100%; height: 36px; padding: 0 8px; border-radius: 8px; background: var(--side2); color: #fff; border: 1px solid rgba(255, 255, 255, .12); }
.ws { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; margin-top: 8px; }
.ws div { background: var(--side2); border-radius: 8px; padding: 8px 4px; text-align: center; }
.ws b { display: block; font-size: 18px; font-weight: 600; color: #fff; line-height: 1.2; font-variant-numeric: tabular-nums; }
.ws span { display: block; font-size: 11px; color: var(--side-muted); margin-top: 2px; }
.side-ft { margin-top: auto; padding: 12px; background: var(--side2); border-radius: 10px; font-size: 12px; line-height: 1.6;
           color: var(--side-muted); overflow-wrap: anywhere; }
.side-ft .mono { font-size: 11px; color: var(--side-text); }
.side-spacer { flex: 1 0 24px; }

/* main column */
.main { flex: 1; min-width: 0; padding: 24px 32px 48px; }
.vh { display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap; margin: 0 0 16px; }
.vh h1 { font-size: 20px; font-weight: 600; margin: 0; text-wrap: balance; overflow-wrap: anywhere; }
.vh .sub { font-size: 13px; color: var(--text3); }
.panel { background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 16px 20px; min-width: 0; }
.ph { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; font-size: 14px; font-weight: 500; margin-bottom: 12px; }
.ph .sub { font-size: 12px; font-weight: 400; color: var(--text3); }
.h2 { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; font-size: 16px; font-weight: 600; margin: 24px 0 12px; }
.h2 .sub { font-size: 12px; font-weight: 400; color: var(--text3); }

/* all projects */
.stats { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 12px; margin-bottom: 12px; }
.stat { background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 12px 16px; min-width: 0; }
.stat .k { font-size: 12px; color: var(--text2); }
.stat .v { font-size: 26px; font-weight: 600; line-height: 1.25; margin-top: 4px; font-variant-numeric: tabular-nums; }
.stat .t { font-size: 12px; color: var(--text3); margin-top: 2px; }
.charts { display: grid; grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr); gap: 12px; margin-bottom: 12px; }
#months { display: block; width: 100%; height: 180px; }
.ax { font-size: 11px; fill: var(--text3); font-variant-numeric: tabular-nums; }
.grid-l { stroke: var(--line); stroke-width: 1; }
.todo-row { display: grid; grid-template-columns: minmax(0, 9em) minmax(0, 1fr) 2.5em; align-items: center; gap: 8px; height: 28px;
            text-decoration: none; border-radius: 6px; }
.todo-row:hover .todo-name { color: var(--accent); }
.todo-name { font-size: 13px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.todo-bar { height: 8px; border-radius: 4px; background: var(--gray); }
.todo-n { font-size: 12px; color: var(--text2); text-align: right; font-variant-numeric: tabular-nums; }
.empty { font-size: 13px; color: var(--text3); }
.brow { display: grid; grid-template-columns: minmax(0, 10em) minmax(0, 1fr) 7em; align-items: center; gap: 12px; height: 22px;
        text-decoration: none; border-radius: 6px; }
.brow:hover .bname { color: var(--accent); }
.bname { font-size: 12px; text-align: right; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: var(--text2); }
.btrack { display: flex; gap: 2px; height: 14px; }
.bcell { flex: 1; border-radius: 2px; background: var(--band0); }
.bwhen { font-size: 12px; color: var(--text3); white-space: nowrap; }
.baxis { position: relative; height: 18px; margin: 4px calc(7em + 12px) 0 calc(10em + 12px); font-size: 11px; color: var(--text3); }
.baxis span { position: absolute; top: 0; white-space: nowrap; }
.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 12px; }
.card { display: flex; flex-direction: column; gap: 8px; background: var(--surface); border: 1px solid var(--line); border-radius: 12px;
        padding: 16px; text-decoration: none; color: inherit; min-width: 0; transition: border-color .15s, background-color .15s; }
.card:hover { border-color: var(--accent); }
.crow { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }
.cname { font-size: 15px; font-weight: 600; overflow-wrap: break-word; min-width: 0; }
.cwhen { font-size: 12px; color: var(--text3); white-space: nowrap; }
.cmeta { display: flex; flex-wrap: wrap; gap: 4px 12px; font-size: 12px; color: var(--text2); font-variant-numeric: tabular-nums; }
.cmeta b { font-weight: 600; color: var(--text); }
.clast { font-size: 13px; line-height: 1.5; color: var(--text2); border-top: 1px solid var(--line); padding-top: 8px;
         display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; overflow-wrap: anywhere; }
.clast .kd { color: var(--text); font-weight: 500; }

/* timeline */
.tools { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 16px; }
.chips { display: flex; flex-wrap: wrap; gap: 8px; }
.dirbox { flex: 1 1 480px; min-width: 0; max-height: 108px; overflow-y: auto; padding: 2px; }
.fchip { display: inline-flex; align-items: center; gap: 6px; height: 28px; padding: 0 12px; border-radius: 14px; border: 1px solid var(--line2);
         background: var(--surface); color: var(--text2); font-size: 12px; cursor: pointer; transition: background-color .15s, border-color .15s; }
.fchip:hover { border-color: var(--accent); }
.fchip[aria-pressed="true"] { background: var(--accent-soft); border-color: var(--accent); color: var(--text); }
.fchip .n { color: var(--text3); font-variant-numeric: tabular-nums; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: var(--c, var(--gray)); flex: 0 0 8px; }
.seg { display: inline-flex; padding: 2px; background: var(--surface); border: 1px solid var(--line2); border-radius: 8px; }
.seg button { height: 28px; padding: 0 12px; border: 0; border-radius: 6px; background: transparent; color: var(--text2); font-size: 12px; cursor: pointer; }
.seg button[aria-pressed="true"] { background: var(--accent-soft); color: var(--text); font-weight: 500; }
.tsp-colhead { display: grid; grid-template-columns: 1fr 1fr; max-width: 1040px; margin: 0 auto 4px; font-size: 12px; font-weight: 500;
               color: var(--text3); text-align: center; }
.tsp-wrap { position: relative; max-width: 1040px; margin: 0 auto; }
.tsp-spine { position: absolute; left: 50%; top: 0; bottom: 0; width: 2px; background: var(--line2); transform: translateX(-1px); }
.tsp-day { position: relative; text-align: center; margin: 24px 0 12px; z-index: 2; }
.tsp-day b { display: inline-block; background: var(--pill); color: var(--pill-text); font-size: 12px; font-weight: 500; padding: 4px 14px;
             border-radius: 999px; font-variant-numeric: tabular-nums; }
.tsp-gap { position: relative; text-align: center; margin: 8px 0; z-index: 2; }
.tsp-gap span { display: inline-block; background: var(--bg); color: var(--text3); font-size: 12px; padding: 2px 10px; border: 1px dashed var(--line2);
                border-radius: 999px; }
.tsp-row { position: relative; display: flex; margin: 12px 0; }
.tsp-row.L { justify-content: flex-start; }
.tsp-row.R { justify-content: flex-end; }
.tsp-dot { position: absolute; left: 50%; top: 20px; width: 12px; height: 12px; border-radius: 50%; transform: translate(-50%, -50%);
           background: var(--c); box-shadow: 0 0 0 3px var(--bg); z-index: 3; }
.tsp-tick { position: absolute; top: 20px; height: 1px; width: 5%; background: var(--line2); }
.tsp-row.L .tsp-tick { right: 50%; }
.tsp-row.R .tsp-tick { left: 50%; }
.tsp-card { width: 45%; background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 10px 14px; min-width: 0; }
.tsp-k { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; font-size: 12px; font-weight: 500; color: var(--text2); }
.tsp-k .src { font-family: var(--mono); font-size: 11px; font-weight: 400; color: var(--text3); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; }
.tsp-s { font-size: 13.5px; line-height: 1.55; margin-top: 4px; overflow-wrap: anywhere; }
.tsp-x { font-size: 12.5px; line-height: 1.5; margin-top: 4px; color: var(--text2); overflow-wrap: anywhere; }
.old .tsp-s, .old .tl-sum { color: var(--text3); }
.st { font-weight: 400; color: var(--text3); }
.tl-group { max-width: 1040px; margin: 0 auto 16px; }
.tl-date { display: flex; justify-content: space-between; font-size: 12px; font-weight: 500; color: var(--text3); padding: 8px 0 6px;
           border-bottom: 1px solid var(--line2); }
.tl-item { display: grid; grid-template-columns: 11em minmax(0, 1fr); gap: 12px; padding: 8px 0; border-bottom: 1px solid var(--line); }
.tl-badge { display: flex; align-items: baseline; gap: 6px; font-size: 12px; color: var(--text2); }
.tl-badge .dot { transform: translateY(-1px); }
.tl-sum { font-size: 13.5px; overflow-wrap: anywhere; }
.tl-meta { font-family: var(--mono); font-size: 11px; color: var(--text3); margin-top: 2px; overflow-wrap: anywhere; }

/* file map */
.fmap { position: relative; background: var(--surface); border: 1px solid var(--line); border-radius: 12px; overflow: auto; }
.fmap svg { display: block; }
.ztools { display: flex; align-items: center; gap: 8px; }
.note { font-size: 12px; color: var(--text3); }
.zbtn { height: 28px; min-width: 28px; padding: 0 10px; border: 1px solid var(--line2); border-radius: 8px; background: var(--surface);
        color: var(--text); font-size: 13px; cursor: pointer; }
.zbtn:hover { border-color: var(--accent); }
.f-head { font-size: 12px; font-weight: 500; fill: var(--text3); }
.f-link { fill: none; stroke: var(--line2); stroke-width: 1.5; }
.f-link.hot { stroke: var(--red); stroke-width: 2; }
.f-arrow { fill: var(--line2); }
.f-arrow.hot { fill: var(--red); }
.f-proj { fill: var(--pill); }
.f-proj-t { fill: var(--pill-text); font-size: 14px; font-weight: 600; }
.f-proj-s { fill: var(--pill-text); opacity: .75; font-size: 11px; }
.f-box { fill: var(--surface2); stroke: var(--line2); }
.f-file { fill: var(--surface); stroke: var(--line2); cursor: pointer; }
.f-file.hot { stroke: var(--red); stroke-width: 1.8; }
.f-file:hover { stroke: var(--accent); }
.f-t { font-size: 12.5px; font-weight: 500; fill: var(--text); }
.f-s { font-size: 11px; fill: var(--text2); }
.f-chip rect { fill: var(--surface); stroke: var(--line2); }
.f-chip { cursor: pointer; }
.f-chip:hover rect { stroke: var(--accent); }
.f-chip text { font-size: 11px; fill: var(--text); }
.f-rec { fill: var(--surface2); stroke: var(--line2); }
.f-rec-t { font-family: var(--mono); font-size: 11.5px; fill: var(--text); }

/* entry list (file map) */
.scrim { position: fixed; inset: 0; background: var(--scrim); display: flex; align-items: center; justify-content: center; padding: 24px; z-index: 50; }
.modal { background: var(--surface); color: var(--text); border: 1px solid var(--line); border-radius: 14px; width: 100%; max-width: 760px;
         max-height: 80vh; overflow: auto; padding: 20px 24px; }
.mh { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; margin-bottom: 8px; }
.mh h2 { font-size: 15px; font-weight: 600; margin: 0; overflow-wrap: anywhere; }

@media (max-width: 1280px) { .stats { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (max-width: 860px) {
  .app { flex-direction: column; }
  .side-col { width: auto; flex: none; }
  .side { position: static; height: auto; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 4px 8px;
          padding: 12px max(16px, env(safe-area-inset-right, 0px)) 16px max(16px, env(safe-area-inset-left, 0px)); }
  .brand, .pick, .ws, label.navlbl { grid-column: 1 / -1; }
  .brand { padding: 0 0 4px; }
  #lbl-views, .side-spacer, .side-ft { display: none; }
  .nav { justify-content: center; margin: 0; padding: 0 6px; }
  .nav .nic { display: none; }
  label.navlbl { margin: 8px 0 4px; }
  .main { padding: 20px max(16px, env(safe-area-inset-right, 0px)) 40px max(16px, env(safe-area-inset-left, 0px)); }
  .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .charts { grid-template-columns: 1fr; }
  .brow { grid-template-columns: minmax(0, 6em) minmax(0, 1fr) 5.5em; gap: 8px; }
  .baxis { margin: 4px calc(5.5em + 8px) 0 calc(6em + 8px); }
  .tsp-colhead { display: none; }
  .tsp-spine, .tsp-dot { left: 6px; }
  .tsp-row.L, .tsp-row.R { justify-content: flex-end; }
  .tsp-card { width: calc(100% - 24px); }
  .tsp-tick { display: none; }
  .tl-item { grid-template-columns: 1fr; gap: 2px; }
}
</style>
</head>
<body>
<div class="app">
  <div class="side-col"><aside class="side">
    <div class="brand">memo-cross</div>
    <div class="navlbl" id="lbl-views"></div>
    <button class="nav" data-view="projects"><svg class="nic" viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg><span></span></button>
    <button class="nav" data-view="timeline"><svg class="nic" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15 14"/></svg><span></span></button>
    <button class="nav" data-view="files"><svg class="nic" viewBox="0 0 24 24"><circle cx="12" cy="5" r="2.6"/><circle cx="5" cy="19" r="2.6"/><circle cx="19" cy="19" r="2.6"/><line x1="12" y1="7.5" x2="5.8" y2="16.6"/><line x1="12" y1="7.5" x2="18.2" y2="16.6"/></svg><span></span></button>
    <label class="navlbl" id="lbl-project" for="pick"></label>
    <select class="pick" id="pick"></select>
    <div class="ws" id="ws"></div>
    <div class="side-spacer"></div>
    <div class="side-ft" id="side-ft"></div>
  </aside></div>
  <main class="main">
    <section class="view" id="v-projects" hidden>
      <div class="vh"><h1 id="p-title"></h1><span class="sub" id="p-sub"></span></div>
      <div class="stats" id="p-stats"></div>
      <div class="charts">
        <div class="panel"><div class="ph"><span id="m-title"></span><span class="sub" id="m-sub"></span></div><svg id="months" role="img"></svg></div>
        <div class="panel"><div class="ph"><span id="t-title"></span></div><div id="todos"></div></div>
      </div>
      <div class="panel"><div class="ph"><span id="b-title"></span><span class="sub" id="b-sub"></span></div><div id="band"></div><div class="baxis" id="baxis"></div></div>
      <div class="h2"><span id="c-title"></span><span class="sub" id="c-sub"></span></div>
      <div class="cards" id="cards"></div>
    </section>
    <section class="view" id="v-timeline" hidden>
      <div class="vh"><h1 id="tl-title"></h1><span class="sub" id="tl-sub"></span></div>
      <div class="tools"><div class="chips" id="tl-chips"></div><div class="seg" id="tl-mode"></div></div>
      <div id="tl-spine"><div class="tsp-colhead"><span id="col-l"></span><span id="col-r"></span></div><div class="tsp-wrap"><div class="tsp-spine"></div><div id="tsp-body"></div></div></div>
      <div id="tl-list" hidden></div>
    </section>
    <section class="view" id="v-files" hidden>
      <div class="vh"><h1 id="f-title"></h1><span class="sub" id="f-sub"></span></div>
      <div class="tools"><div class="chips dirbox" id="f-dirs"></div><div class="ztools"><span class="note" id="f-note"></span><button class="zbtn" id="z-out"></button><button class="zbtn" id="z-in"></button><button class="zbtn" id="z-fit"></button></div></div>
      <div class="fmap" id="fmap"></div>
    </section>
  </main>
</div>
<div class="scrim" id="scrim" hidden><div class="modal" role="dialog" aria-modal="true" aria-labelledby="mh-title"><div class="mh"><h2 id="mh-title"></h2><button class="zbtn" id="mh-close"></button></div><div id="mh-body"></div></div></div>
<script>
(function () {
"use strict";
var D = {{DATA}};
var T = D.words, P = D.projects;
var BY = {};
P.forEach(function (p) { BY[p.name] = p; });
var KIND_ORDER = ["decision", "rejection", "constraint", "log", "done", "incident", "attempt"];
var COLOR = { decision: "var(--accent)", constraint: "var(--accent)", rejection: "var(--gray)", log: "var(--gray)",
              done: "var(--green)", incident: "var(--red)", minor: "var(--amber)",
              failed: "var(--red)", partial: "var(--amber)", worked: "var(--green)" };
var SIDE = { incident: "L", minor: "L", attempt: "L" };
var state = { view: D.start.view, project: D.start.project, kinds: null, mode: "spine", dirs: null, zoom: null };

function $(id) { return document.getElementById(id); }
function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
    return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
  });
}
function num(n) { return Number(n).toLocaleString(D.locale); }
/* fmt(key, args...): %d and %s in order; a count format "one|many" picks by the first number */
function fmt(key) {
  var args = [].slice.call(arguments, 1), s = T[key], i = 0, bar = s.indexOf("|");
  if (bar >= 0) s = args[0] === 1 ? s.slice(0, bar) : s.slice(bar + 1);
  return s.replace(/%[ds]/g, function (m) { var v = args[i++]; return m === "%d" ? num(v) : String(v); });
}
function dayNum(s) { var p = s.split("-"); return Date.UTC(+p[0], +p[1] - 1, +p[2]) / 864e5; }
var TODAY = dayNum(D.today);
function ago(s) {
  if (!s) return "";
  var n = TODAY - dayNum(s);
  if (n <= 0) return T.viz_today;
  if (n === 1) return T.viz_yesterday;
  if (n < 60) return fmt("viz_days_ago", n);
  return fmt("viz_months_ago", Math.round(n / 30));
}
function dayLabel(s) {
  return new Date(dayNum(s) * 864e5).toLocaleDateString(D.locale, { weekday: "short", year: "numeric", month: "short", day: "numeric", timeZone: "UTC" });
}
function color(e) { return COLOR[e.k === "attempt" ? e.o : e.k] || "var(--gray)"; }
function kindLabel(e) {
  if (e.k === "attempt") return fmt("viz_attempt_label", T.outcomes[e.o] || e.o);
  var s = T["viz_kind_" + e.k] + (e.n ? " " + e.n : "");
  return s;
}
function statusLabel(e) { return e.s ? ' <span class="st">' + esc(T.status[e.s] || e.s) + "</span>" : ""; }
function group(e) { return e.k === "minor" ? "incident" : e.k; }

/* ---- shell ---- */
$("lbl-views").textContent = T.viz_views;
$("lbl-project").textContent = T.viz_project;
var NAV = { projects: T.viz_nav_projects, timeline: T.viz_nav_timeline, files: T.viz_nav_files };
document.querySelectorAll(".nav").forEach(function (b) {
  b.querySelector("span").textContent = NAV[b.dataset.view];
  b.addEventListener("click", function () { go(b.dataset.view, state.project); });
});
var pick = $("pick");
pick.innerHTML = P.map(function (p) { return '<option value="' + esc(p.name) + '">' + esc(p.name) + "</option>"; }).join("");
pick.addEventListener("change", function () { go(state.view === "projects" ? "timeline" : state.view, pick.value); });
$("side-ft").innerHTML = esc(fmt("viz_generated", D.today)) + '<br><span class="mono">' + esc(D.config) +
  '</span><br><span class="mono">$ memo-cross visualize</span>';

function go(view, project) {
  var h = "#" + view + (view !== "projects" && project ? "/" + encodeURIComponent(project) : "");
  if (location.hash !== h) location.hash = h; else show(view, project);
}
function fromHash() {
  var m = /^#(projects|timeline|files)(?:\/(.+))?$/.exec(location.hash);
  if (!m) return show(state.view, state.project);
  var name = m[2] ? decodeURIComponent(m[2]) : state.project;
  show(m[1], BY[name] ? name : state.project);
}
window.addEventListener("hashchange", fromHash);

function show(view, project) {
  if (project !== state.project) { state.kinds = null; state.dirs = null; state.zoom = null; }
  state.view = view; state.project = project;
  document.querySelectorAll(".nav").forEach(function (b) {
    if (b.dataset.view === view) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  });
  ["projects", "timeline", "files"].forEach(function (v) { $("v-" + v).hidden = v !== view; });
  pick.value = project;
  var p = BY[project];
  $("ws").innerHTML = p ? [[p.counts.decisions, T.viz_ws_decisions], [p.counts.log, T.viz_ws_log], [p.counts.incidents, T.viz_ws_incidents]]
    .map(function (x) { return "<div><b>" + num(x[0]) + "</b><span>" + esc(x[1]) + "</span></div>"; }).join("") : "";
  if (view === "projects") renderProjects();
  else if (view === "timeline") renderTimeline(p);
  else renderFiles(p);
  window.scrollTo(0, 0);
}

/* ---- all projects (projectmem's global dashboard) ---- */
var projectsDone = false;
function renderProjects() {
  if (projectsDone) { drawMonths(); return; }
  projectsDone = true;
  var sum = function (k) { return P.reduce(function (a, p) { return a + p.counts[k]; }, 0); };
  var recent = function (kinds) {
    return P.reduce(function (a, p) {
      return a + p.entries.filter(function (e) { return kinds.indexOf(group(e)) >= 0 && !e.s && TODAY - dayNum(e.d) < 30; }).length;
    }, 0);
  };
  var last = P.reduce(function (a, p) { return p.last > a ? p.last : a; }, "");
  $("p-title").textContent = T.viz_nav_projects;
  $("p-sub").textContent = fmt("viz_projects_sub", P.length, last || "-");
  var active = P.filter(function (p) { return p.counts.recent > 0; }).length;
  var tiles = [
    [T.viz_stat_projects, P.length, fmt("viz_active30", active)],
    [T.viz_stat_decisions, sum("decisions"), fmt("viz_last30", recent(["decision"]))],
    [T.viz_stat_constraints, sum("constraints"), fmt("viz_last30", recent(["constraint"]))],
    [T.viz_stat_log, sum("log"), fmt("viz_last30", recent(["log", "done"]))],
    [T.viz_stat_incidents, sum("incidents"), fmt("viz_last30", recent(["incident"]))],
    [T.viz_stat_todos, sum("todos"), ""]
  ];
  $("p-stats").innerHTML = tiles.map(function (t) {
    return '<div class="stat"><div class="k">' + esc(t[0]) + '</div><div class="v">' + num(t[1]) + '</div><div class="t">' + esc(t[2] || "\u00a0") + "</div></div>";
  }).join("");
  $("m-title").textContent = T.viz_months_title;
  $("m-sub").textContent = T.viz_months_sub;
  drawMonths();
  $("t-title").textContent = T.viz_todos_title;
  var withTodos = P.filter(function (p) { return p.counts.todos > 0; }).sort(function (a, b) { return b.counts.todos - a.counts.todos || (a.name < b.name ? -1 : 1); }).slice(0, 8);
  var tmax = withTodos.length ? withTodos[0].counts.todos : 1;
  $("todos").innerHTML = withTodos.length ? withTodos.map(function (p) {
    return '<a class="todo-row" href="#timeline/' + encodeURIComponent(p.name) + '" title="' + esc(p.name) + '"><span class="todo-name">' + esc(p.name) +
      '</span><span><span class="todo-bar" style="display:block;width:' + Math.max(4, p.counts.todos / tmax * 100) + '%"></span></span><span class="todo-n">' + num(p.counts.todos) + "</span></a>";
  }).join("") : '<div class="empty">' + esc(T.viz_todos_none) + "</div>";
  $("b-title").textContent = T.viz_band_title;
  $("b-sub").textContent = T.viz_band_sub;
  var rows = P.filter(function (p) { return p.weeks.some(function (v) { return v; }); })
    .sort(function (a, b) { return a.last < b.last ? 1 : a.last > b.last ? -1 : (a.name < b.name ? -1 : 1); });
  $("band").innerHTML = rows.map(function (p) {
    var mx = Math.max.apply(null, p.weeks.concat([1]));
    var cells = p.weeks.map(function (v) {
      var a = v ? (0.2 + 0.8 * v / mx).toFixed(2) : 0;
      return '<span class="bcell" title="' + esc(fmt("viz_n_entries", v)) + '"' + (v ? ' style="background:rgba(var(--band),' + a + ')"' : "") + "></span>";
    }).join("");
    return '<a class="brow" href="#timeline/' + encodeURIComponent(p.name) + '"><span class="bname">' + esc(p.name) + '</span><span class="btrack">' + cells +
      '</span><span class="bwhen">' + esc(ago(p.last)) + "</span></a>";
  }).join("") || '<div class="empty">' + esc(T.viz_no_entries) + "</div>";
  var W = P.length ? P[0].weeks.length : 32;
  $("baxis").innerHTML = rows.length ? D.band_axis.map(function (x) {
    return '<span style="left:' + (x[0] / W * 100).toFixed(2) + '%">' + esc(x[1]) + "</span>";
  }).join("") : "";
  $("c-title").textContent = T.viz_cards_title;
  $("c-sub").textContent = T.viz_cards_sub;
  var order = P.slice().sort(function (a, b) { return a.last < b.last ? 1 : a.last > b.last ? -1 : (a.name < b.name ? -1 : 1); });
  $("cards").innerHTML = order.map(function (p) {
    var c = p.counts, e = p.entries[0];
    var meta = [fmt("viz_n_decisions", c.decisions), fmt("viz_n_log", c.log), fmt("viz_n_incidents", c.incidents)];
    if (c.todos) meta.push(fmt("viz_n_todos", c.todos));
    var metaHtml = meta.map(function (s) { return "<span>" + esc(s).replace(/([\d,]+)/, "<b>$1</b>") + "</span>"; }).join("");
    var lastHtml = e ? '<span class="kd">' + esc(kindLabel(e)) + "</span> " + esc(e.t) : esc(T.viz_no_entries);
    return '<a class="card" href="#timeline/' + encodeURIComponent(p.name) + '" title="' + esc(p.root) + '"><div class="crow"><span class="cname">' + esc(p.name).replace(/([_-])/g, "$1<wbr>") +
      '</span><span class="cwhen">' + (p.last ? esc(fmt("viz_updated", ago(p.last))) : "") + '</span></div><div class="cmeta">' + metaHtml +
      '</div><div class="clast">' + lastHtml + "</div></a>";
  }).join("");
}

function drawMonths() {
  var svg = $("months"), lab = D.months.labels, val = D.months.values;
  var mx = Math.max.apply(null, val.concat([1]));
  var step = Math.pow(10, Math.floor(Math.log10(mx)));
  var top = Math.ceil(mx / step) * step;
  if (top / step > 5) { step *= 2; top = Math.ceil(mx / step) * step; }
  var W = Math.max(280, svg.clientWidth || 600), H = 180, L = 14 + textW(num(top), 11), R = 20 + textW(num(val[val.length - 1]), 11), TOP = 16, B = 26;
  var X = function (i) { return L + i / Math.max(1, val.length - 1) * (W - L - R); };
  var Y = function (v) { return TOP + (1 - v / top) * (H - TOP - B); };
  var out = [];
  for (var g = 0; g <= top; g += step) {
    out.push('<line class="grid-l" x1="' + L + '" x2="' + (W - R) + '" y1="' + Y(g) + '" y2="' + Y(g) + '"/>');
    out.push('<text class="ax" x="' + (L - 8) + '" y="' + (Y(g) + 4) + '" text-anchor="end">' + num(g) + "</text>");
  }
  var pts = val.map(function (v, i) { return X(i) + "," + Y(v); });
  out.push('<path d="M' + X(0) + "," + Y(0) + " L" + pts.join(" L") + " L" + X(val.length - 1) + "," + Y(0) + ' Z" fill="var(--accent)" fill-opacity=".08"/>');
  out.push('<polyline points="' + pts.join(" ") + '" fill="none" stroke="var(--accent)" stroke-width="2" stroke-linejoin="round"/>');
  val.forEach(function (v, i) {
    var lastPt = i === val.length - 1;
    out.push('<circle cx="' + X(i) + '" cy="' + Y(v) + '" r="' + (lastPt ? 4.5 : 3) + '" fill="' + (lastPt ? "var(--accent)" : "var(--surface)") +
      '" stroke="var(--accent)" stroke-width="2"><title>' + esc(lab[i] + ": " + fmt("viz_n_entries", v)) + "</title></circle>");
    out.push('<text class="ax" x="' + X(i) + '" y="' + (H - 6) + '" text-anchor="middle">' + esc(lab[i]) + "</text>");
  });
  var lv = val[val.length - 1];
  out.push('<text class="ax" x="' + (X(val.length - 1) + 9) + '" y="' + (Y(lv) + 4) + '" style="fill:var(--text);font-weight:500">' + num(lv) + "</text>");
  svg.setAttribute("viewBox", "0 0 " + W + " " + H);
  svg.setAttribute("aria-label", T.viz_months_title);
  svg.innerHTML = out.join("");
}
var resizeTimer;
window.addEventListener("resize", function () {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(function () { if (state.view === "projects") drawMonths(); }, 120);
});

/* ---- timeline (projectmem's "spine") ---- */
function renderTimeline(p) {
  $("tl-title").textContent = p ? p.name : "";
  var es = p ? p.entries : [];
  $("tl-sub").textContent = es.length ? fmt("viz_timeline_sub", es.length, es[es.length - 1].d, es[0].d) : T.viz_no_entries;
  var counts = {};
  es.forEach(function (e) { counts[group(e)] = (counts[group(e)] || 0) + 1; });
  var present = KIND_ORDER.filter(function (k) { return counts[k]; });
  if (!state.kinds) state.kinds = present.slice();
  var all = state.kinds.length === present.length;
  var chip = function (k, label, n, on, c) {
    return '<button class="fchip" data-k="' + k + '" aria-pressed="' + on + '">' + (c ? '<span class="dot" style="--c:' + c + '"></span>' : "") +
      esc(label) + (n != null ? ' <span class="n">' + num(n) + "</span>" : "") + "</button>";
  };
  $("tl-chips").innerHTML = chip("*", T.viz_all, es.length, all, null) + present.map(function (k) {
    var c = k === "attempt" ? "var(--red)" : COLOR[k];
    return chip(k, T["viz_kind_" + k], counts[k], state.kinds.indexOf(k) >= 0, c);
  }).join("");
  $("tl-chips").querySelectorAll(".fchip").forEach(function (b) {
    b.addEventListener("click", function () {
      var k = b.dataset.k;
      if (k === "*") state.kinds = all ? [] : present.slice();
      else if (state.kinds.indexOf(k) >= 0) state.kinds = state.kinds.filter(function (x) { return x !== k; });
      else state.kinds = state.kinds.concat([k]);
      renderTimeline(p);
    });
  });
  $("tl-mode").innerHTML = ["spine", "list"].map(function (m) {
    return '<button data-m="' + m + '" aria-pressed="' + (state.mode === m) + '">' + esc(T["viz_" + m]) + "</button>";
  }).join("");
  $("tl-mode").querySelectorAll("button").forEach(function (b) {
    b.addEventListener("click", function () { state.mode = b.dataset.m; renderTimeline(p); });
  });
  var shown = es.filter(function (e) { return state.kinds.indexOf(group(e)) >= 0; });
  $("tl-spine").hidden = state.mode !== "spine";
  $("tl-list").hidden = state.mode !== "list";
  $("col-l").textContent = T.viz_col_problems;
  $("col-r").textContent = T.viz_col_work;
  if (state.mode === "spine") renderSpine(shown); else renderList(shown);
}

function renderSpine(es) {
  var html = [], lastDay = null;
  es.forEach(function (e) {
    if (e.d !== lastDay) {
      if (lastDay && dayNum(lastDay) - dayNum(e.d) > 7) html.push('<div class="tsp-gap"><span>' + esc(fmt("viz_gap", dayNum(lastDay) - dayNum(e.d) - 1)) + "</span></div>");
      html.push('<div class="tsp-day"><b>' + esc(dayLabel(e.d)) + "</b></div>");
      lastDay = e.d;
    }
    var side = SIDE[e.k] || "R";
    html.push('<div class="tsp-row ' + side + (e.s ? " old" : "") + '"><div class="tsp-tick"></div><div class="tsp-dot" style="--c:' + color(e) + '"></div>' +
      '<div class="tsp-card"><div class="tsp-k"><span>' + esc(kindLabel(e)) + statusLabel(e) + '</span><span class="src" title="' + esc(e.src) + '">' + esc(e.src) + "</span></div>" +
      '<div class="tsp-s">' + esc(e.t) + "</div>" + (e.x ? '<div class="tsp-x' + (e.k === "attempt" ? " mono" : "") + '">' + esc(e.x) + "</div>" : "") + "</div></div>");
  });
  $("tsp-body").innerHTML = html.join("") || '<div class="empty" style="text-align:center;padding:48px 0">' + esc(T.viz_no_entries) + "</div>";
}

function entryRows(es) {
  return es.map(function (e) {
    return '<div class="tl-item' + (e.s ? " old" : "") + '"><div class="tl-badge"><span class="dot" style="--c:' + color(e) + '"></span><span>' + esc(kindLabel(e)) + statusLabel(e) +
      '</span></div><div><div class="tl-sum">' + esc(e.t) + '</div><div class="tl-meta">' + esc(e.d + "  " + e.src + (e.x && e.k === "attempt" ? "  " + e.x : "")) + "</div></div></div>";
  }).join("");
}

function renderList(es) {
  var groups = [], cur = null;
  es.forEach(function (e) { if (!cur || cur.d !== e.d) { cur = { d: e.d, es: [] }; groups.push(cur); } cur.es.push(e); });
  $("tl-list").innerHTML = groups.map(function (g) {
    return '<div class="tl-group"><div class="tl-date"><span>' + esc(dayLabel(g.d)) + "</span><span>" + esc(fmt("viz_n_entries", g.es.length)) + "</span></div>" + entryRows(g.es) + "</div>";
  }).join("") || '<div class="empty" style="text-align:center;padding:48px 0">' + esc(T.viz_no_entries) + "</div>";
}

/* ---- file map (projectmem's Project Map "flow") ---- */
var CHIPS = [["failed", "viz_chip_failed"], ["partial", "viz_chip_partial"], ["worked", "viz_chip_worked"], ["incident", "viz_chip_incident"],
             ["decision", "viz_chip_decision"], ["log", "viz_chip_log"]];
var CHIP_COLOR = { failed: "var(--red)", partial: "var(--amber)", worked: "var(--green)", incident: "var(--red)", decision: "var(--accent)", log: "var(--gray)" };
var FILE_CAP = 40;
function textW(s, size) {
  var w = 0;
  for (var i = 0; i < s.length; i++) w += s.charCodeAt(i) > 0x2e7f ? size : size * 0.6;
  return w;
}
function clipTo(s, size, max) {
  if (textW(s, size) <= max) return s;
  while (s.length > 1 && textW("\u2026" + s, size) > max) s = s.slice(1);
  return "\u2026" + s;
}
function clipEnd(s, size, max) {
  if (textW(s, size) <= max) return s;
  while (s.length > 1 && textW(s + "\u2026", size) > max) s = s.slice(0, -1);
  return s + "\u2026";
}
function dirLabel(d) { return d || T.viz_root_dir; }

function renderFiles(p) {
  $("f-title").textContent = p ? p.name : "";
  var files = p ? p.files : [];
  $("f-sub").textContent = fmt("viz_n_files", files.length);
  var dirCount = {};
  files.forEach(function (f) { dirCount[f.dir] = (dirCount[f.dir] || 0) + 1; });
  var dirNames = Object.keys(dirCount).sort(function (a, b) { return dirCount[b] - dirCount[a] || (a < b ? -1 : 1); });
  if (!state.dirs) state.dirs = dirNames.slice();
  var allOn = state.dirs.length === dirNames.length;
  var host = $("f-dirs");
  if (dirNames.length > 1) {
    host.innerHTML = '<button class="fchip" data-d="*" aria-pressed="' + allOn + '">' + esc(T.viz_all) + ' <span class="n">' + num(files.length) + "</span></button>" +
      dirNames.map(function (d, i) {
        return '<button class="fchip" data-i="' + i + '" aria-pressed="' + (state.dirs.indexOf(d) >= 0) + '" title="' + esc(dirLabel(d)) + '">' +
          esc(clipTo(dirLabel(d), 12, 220)) + ' <span class="n">' + num(dirCount[d]) + "</span></button>";
      }).join("");
    host.querySelectorAll(".fchip").forEach(function (b) {
      b.addEventListener("click", function () {
        if (b.dataset.d === "*") state.dirs = allOn ? [] : dirNames.slice();
        else {
          var d = dirNames[+b.dataset.i];
          state.dirs = state.dirs.indexOf(d) >= 0 ? state.dirs.filter(function (x) { return x !== d; }) : state.dirs.concat([d]);
        }
        renderFiles(p);
      });
    });
  } else host.innerHTML = "";
  var vis = files.filter(function (f) { return state.dirs.indexOf(f.dir) >= 0; });
  var shown = vis.slice(0, FILE_CAP);
  $("f-note").textContent = vis.length > FILE_CAP ? fmt("viz_top_files", FILE_CAP, vis.length) : "";
  var map = $("fmap");
  if (!shown.length) {
    map.innerHTML = '<div class="empty" style="padding:48px 24px">' + esc(files.length ? T.viz_no_dirs : T.viz_no_files) + "</div>";
    return;
  }
  var dirs = {};
  shown.forEach(function (f) { (dirs[f.dir] = dirs[f.dir] || []).push(f); });
  var dnames = Object.keys(dirs).sort();
  var rowH = 60, projX = 16, projW = 144, dirX = 188, dirW = 168, fileX = 388, fileW = 188, actX = 612, top = 84;
  var y = top, fpos = [], dpos = {};
  dnames.forEach(function (d) {
    var ys = dirs[d].map(function (f) { fpos.push([f, y]); y += rowH; return y - rowH; });
    dpos[d] = (ys[0] + ys[ys.length - 1]) / 2;
  });
  var H = Math.max(360, y + 24);
  var projY = (top + y - rowH) / 2;
  var recFiles = {};
  var parts = [], links = [];
  var link = function (x1, y1, x2, y2, hot) {
    var mx = (x1 + x2) / 2;
    links.push('<path class="f-link' + (hot ? " hot" : "") + '" marker-end="url(#f-arrow' + (hot ? "-hot" : "") + ')" d="M' + x1 + "," + y1 + " C" + mx + "," + y1 + " " + mx + "," + y2 + " " + (x2 - 5) + "," + y2 + '"/>');
  };
  var maxX = actX;
  var rowChips = fpos.map(function (fy) {
    var f = fy[0], c = f.c, cx = actX, out = [];
    CHIPS.forEach(function (spec) {
      var n = c[spec[0]];
      if (!n) return;
      var txt = fmt(spec[1], n), w = Math.ceil(textW(txt, 11) + 30);
      out.push({ k: spec[0], txt: txt, x: cx, w: w });
      cx += w + 8;
    });
    maxX = Math.max(maxX, cx);
    var srcs = {};
    f.e.forEach(function (i) { var s = p.entries[i].src.replace(/:\d+$/, ""); srcs[s] = 1; recFiles[s] = (recFiles[s] || 0) + 1; });
    return { f: f, y: fy[1], chips: out, end: cx, srcs: Object.keys(srcs) };
  });
  var recX = maxX + 44, recW = 0;
  var rnames = Object.keys(recFiles).sort();
  rnames.forEach(function (r) { recW = Math.max(recW, textW(r, 11.5) + 32); });
  recW = Math.max(120, Math.ceil(recW));
  var W = recX + recW + 16;
  var recH = 36, recGap = 12, recTop = projY - (rnames.length * (recH + recGap) - recGap) / 2;
  var rpos = {};
  rnames.forEach(function (r, i) { rpos[r] = recTop + i * (recH + recGap) + recH / 2; });
  [[T.viz_col_project, projX + projW / 2], [T.viz_col_dirs, dirX + dirW / 2], [T.viz_col_files, fileX + fileW / 2], [T.viz_col_what, actX + (maxX - actX) / 2], [T.viz_col_records, recX + recW / 2]]
    .forEach(function (h) { parts.push('<text class="f-head" x="' + h[1] + '" y="44" text-anchor="middle">' + esc(h[0]) + "</text>"); });
  parts.push('<rect class="f-proj" x="' + projX + '" y="' + (projY - 26) + '" width="' + projW + '" height="52" rx="12"/>');
  parts.push('<text class="f-proj-t" x="' + (projX + projW / 2) + '" y="' + (projY - 3) + '" text-anchor="middle"><title>' + esc(p.name) + "</title>" + esc(clipEnd(p.name, 14, projW - 20)) + "</text>");
  parts.push('<text class="f-proj-s" x="' + (projX + projW / 2) + '" y="' + (projY + 15) + '" text-anchor="middle">' + esc(fmt("viz_n_entries", p.entries.length)) + "</text>");
  dnames.forEach(function (d) {
    var yc = dpos[d];
    link(projX + projW, projY, dirX, yc, false);
    parts.push('<rect class="f-box" x="' + dirX + '" y="' + (yc - 21) + '" width="' + dirW + '" height="42" rx="10"/>');
    parts.push('<text class="f-t" x="' + (dirX + dirW / 2) + '" y="' + (yc - 2) + '" text-anchor="middle"><title>' + esc(dirLabel(d)) + "</title>" + esc(clipTo(dirLabel(d), 12.5, dirW - 20)) + "</text>");
    parts.push('<text class="f-s" x="' + (dirX + dirW / 2) + '" y="' + (yc + 14) + '" text-anchor="middle">' + esc(fmt("viz_n_files", dirs[d].length)) + "</text>");
  });
  rowChips.forEach(function (r, ri) {
    var f = r.f, yy = r.y;
    link(dirX + dirW, dpos[f.dir], fileX, yy, f.hot);
    parts.push('<g data-f="' + ri + '"><title>' + esc(f.p) + '</title><rect class="f-file' + (f.hot ? " hot" : "") + '" x="' + fileX + '" y="' + (yy - 21) + '" width="' + fileW + '" height="42" rx="10"/>' +
      '<text class="f-t" x="' + (fileX + 12) + '" y="' + (yy - 2) + '" style="pointer-events:none">' + esc(clipEnd(f.name, 12.5, fileW - 24)) + "</text>" +
      '<text class="f-s" x="' + (fileX + 12) + '" y="' + (yy + 14) + '" style="pointer-events:none">' + esc(fmt("viz_n_entries", f.e.length)) + "</text></g>");
    link(fileX + fileW, yy, actX, yy, f.hot);
    r.chips.forEach(function (ch) {
      parts.push('<g class="f-chip" data-f="' + ri + '" data-k="' + ch.k + '"><rect x="' + ch.x + '" y="' + (yy - 12) + '" width="' + ch.w + '" height="24" rx="12"/>' +
        '<circle cx="' + (ch.x + 13) + '" cy="' + yy + '" r="4" fill="' + CHIP_COLOR[ch.k] + '"/>' +
        '<text x="' + (ch.x + 22) + '" y="' + (yy + 4) + '">' + esc(ch.txt) + "</text></g>");
    });
    r.srcs.forEach(function (s) { link(r.end, yy, recX, rpos[s] + (yy > rpos[s] ? 8 : yy < rpos[s] ? -8 : 0), false); });
  });
  rnames.forEach(function (r) {
    parts.push('<rect class="f-rec" x="' + recX + '" y="' + (rpos[r] - recH / 2) + '" width="' + recW + '" height="' + recH + '" rx="8"/>');
    parts.push('<text class="f-rec-t" x="' + (recX + recW / 2) + '" y="' + (rpos[r] + 4) + '" text-anchor="middle">' + esc(r) + "</text>");
  });
  var fit = Math.min(1, ((map.clientWidth || 1000) - 2) / W);
  if (state.zoom == null) state.zoom = fit >= 0.95 ? fit : 1;
  map.innerHTML = '<svg id="fsvg" viewBox="0 0 ' + W + " " + H + '" width="' + Math.round(W * state.zoom) + '" height="' + Math.round(H * state.zoom) + '" role="img" aria-label="' + esc(T.viz_nav_files) + '">' +
    '<defs><marker id="f-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path class="f-arrow" d="M0,0 L10,5 L0,10 z"/></marker><marker id="f-arrow-hot" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path class="f-arrow hot" d="M0,0 L10,5 L0,10 z"/></marker></defs>' +
    links.join("") + parts.join("") + "</svg>";
  var setZoom = function (k) {
    state.zoom = Math.max(0.3, Math.min(3, k));
    var s = $("fsvg");
    s.setAttribute("width", Math.round(W * state.zoom));
    s.setAttribute("height", Math.round(H * state.zoom));
  };
  $("z-in").onclick = function () { setZoom(state.zoom * 1.25); };
  $("z-out").onclick = function () { setZoom(state.zoom / 1.25); };
  $("z-fit").onclick = function () { setZoom(Math.min(1, ((map.clientWidth || 1000) - 2) / W)); };
  map.querySelectorAll("[data-f]").forEach(function (g) {
    g.style.cursor = "pointer";
    g.addEventListener("click", function () { openFile(p, rowChips[+g.dataset.f].f, g.dataset.k); });
  });
}
$("z-in").textContent = "+"; $("z-in").title = T.viz_zoom_in; $("z-in").setAttribute("aria-label", T.viz_zoom_in);
$("z-out").textContent = "\u2212"; $("z-out").title = T.viz_zoom_out; $("z-out").setAttribute("aria-label", T.viz_zoom_out);
$("z-fit").textContent = T.viz_fit;

function openFile(p, f, k) {
  var es = f.e.map(function (i) { return p.entries[i]; }).filter(function (e) {
    return !k || (e.k === "attempt" ? e.o : ({ minor: "incident", rejection: "decision", constraint: "decision", done: "log" }[e.k] || e.k)) === k;
  });
  $("mh-title").innerHTML = esc(T.viz_entries_on).replace("%s", '<span class="mono">' + esc(f.p) + "</span>");
  $("mh-body").innerHTML = entryRows(es);
  $("scrim").hidden = false;
  $("mh-close").focus();
}
function closeModal() { $("scrim").hidden = true; }
$("mh-close").textContent = T.viz_close;
$("mh-close").addEventListener("click", closeModal);
$("scrim").addEventListener("click", function (ev) { if (ev.target === $("scrim")) closeModal(); });
document.addEventListener("keydown", function (ev) { if (ev.key === "Escape") closeModal(); });

fromHash();
})();
</script>
</body>
</html>
"""
