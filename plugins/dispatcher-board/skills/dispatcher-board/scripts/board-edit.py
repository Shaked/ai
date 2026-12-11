#!/usr/bin/env python3
"""Edit the dispatcher board body offline. Never calls GitHub.

usage: board-edit.py <spec.json> <current-body.md> <new-body.md>

The repository comes from the dispatcher config: $DISPATCHER_CONFIG, else
./.claude/dispatcher-board.json (key "repo", for example "example/app").

Spec keys, all optional:
  remove       [issue numbers]       drop those rows and their state entries
  state        {"<issue>": "text"}   replace the State cell of a row
  health       "Health (...) line"   replace the line that starts with "Health ("
  add          [{session, issue, title, why, model, state, branch, started}]
  started_add  n                     add n to started_today
  known_add    [issue numbers]       add to the known list when missing
  set          {key: value}          set keys in the state block (last_comment_id, fix_rounds, ...)
  lines        {prefix: new line}    replace the first body line that starts with prefix
                                     (Settings and Priority lines, for example "MAX_SESSIONS:")
"""
import json
import os
import re
import sys

EMPTY_ROW = "| (none) | Nothing running | - | - |"
ROW = re.compile(r"^\| \[([\w-]+)\]\([^)]*\) \| \[#(\d+) ")
STATE = re.compile(r"<!-- board-state (\{.*?\}) -->", re.S)


def repo_from_config():
    path = os.environ.get("DISPATCHER_CONFIG") or "./.claude/dispatcher-board.json"
    with open(path) as f:
        repo = json.load(f).get("repo")
    if not repo:
        raise SystemExit(f"no repo in {path}")
    return repo


def cell(text):
    return str(text).replace("|", "\\|")


def edit(body, spec, repo):
    m = STATE.search(body)
    if not m:
        raise SystemExit("no <!-- board-state {...} --> block in the body")
    st = json.loads(m.group(1))
    st.setdefault("running", [])
    st.setdefault("known", [])
    st.setdefault("started_today", 0)
    remove = set(spec.get("remove", []))
    states = spec.get("state", {})
    base = f"https://github.com/{repo}/issues/"

    out, removed_at = [], None
    for line in body.split("\n"):
        mm = ROW.match(line)
        if mm:
            n = int(mm.group(2))
            if n in remove:
                if removed_at is None:
                    removed_at = len(out)
                continue
            if str(n) in states:
                parts = line.split(" | ")
                parts[-1] = states[str(n)] + " |"
                line = " | ".join(parts)
        if "health" in spec and line.startswith("Health ("):
            line = spec["health"]
        for prefix, text in spec.get("lines", {}).items():
            if line.startswith(prefix):
                line = text
        out.append(line)

    st["running"] = [r for r in st["running"] if r["issue"] not in remove]
    new_rows = []
    for a in spec.get("add", []):
        s = a["session"]
        new_rows.append(
            f"| [{s}](https://claude.ai/code/{s}) | [#{a['issue']} {cell(a['title'])}]({base}{a['issue']}) "
            f"({cell(a['why'])}) | {a['model']} | {a['state']} |"
        )
        st["running"].append({
            "issue": a["issue"], "branch": a["branch"], "session": s,
            "model": a["model"].lower(), "started": a["started"],
        })

    rows = [i for i, line in enumerate(out) if ROW.match(line)]
    empty = [i for i, line in enumerate(out) if line.strip() == EMPTY_ROW]
    if new_rows:
        if empty:
            out[empty[0]:empty[0] + 1] = new_rows
        elif rows:
            out[rows[-1] + 1:rows[-1] + 1] = new_rows
        else:
            head = next((i for i, line in enumerate(out) if "Running now" in line), None)
            sep = next((i for i in range(head or 0, len(out)) if re.match(r"^\|[-| :]+\|$", out[i])), None) if head is not None else None
            if sep is None:
                raise SystemExit("no Running now table to add rows to")
            out[sep + 1:sep + 1] = new_rows
    elif not rows and not empty and removed_at is not None:
        out.insert(removed_at, EMPTY_ROW)

    st.update(spec.get("set", {}))
    st["started_today"] += spec.get("started_add", 0)
    for k in spec.get("known_add", []):
        if k not in st["known"]:
            st["known"].append(k)
    new = "\n".join(out).replace(m.group(0), "<!-- board-state " + json.dumps(st, separators=(",", ":")) + " -->")
    return new, st


def main(argv):
    if len(argv) != 4:
        raise SystemExit(__doc__)
    with open(argv[1]) as f:
        spec = json.load(f)
    with open(argv[2]) as f:
        body = f.read()
    new, st = edit(body, spec, repo_from_config())
    with open(argv[3], "w") as f:
        f.write(new)
    print(len(st["running"]), "running", st["started_today"])


if __name__ == "__main__":
    main(sys.argv)
