#!/usr/bin/env python3
"""Edit the dispatcher board body. Calls GitHub only once, to read a configured tracker (GET).

usage: board-edit.py <spec.json> <current-body.md> <new-body.md>

The repository comes from the dispatcher config: $DISPATCHER_CONFIG, else
./.claude/dispatcher-board.json (key "repo", for example "example/app"). The board
and its issues live in "tracker" (default: repo). When the config sets tracker, it
must be a private repository, or the edit is refused (ERR:public-tracker). A config
with an unknown key (top level, or under labels, deploy or picker), or any key
starting with "allow", is refused, as in poll.sh.

Spec keys, all optional:
  remove       [issue numbers]       drop those rows and their running entries
  finished     [issue numbers]       as remove, and add them to finished (done, not yet digested)
  reported_add [issue numbers]       drop them from finished (digested) and set last_digest to now (UTC)
  state        {"<issue>": "text"}   replace the State cell of a row
  health       "Health (...) line"   replace the line that starts with "Health ("; sets last_poll to now (UTC)
  wait_add     [{issue, what, due, set}]  add to waits (replaces the same issue); due YYYY-MM-DDTHH:MM:SSZ,
                                     set (start, default now) the same form
  wait_remove  [issue numbers]       drop those waits
  add         [{session, issue, title, why, model, state, branch, started, repo}]
                                     repo (optional, owner/name): the item is in another repository;
                                     its row links there as owner/name#n
  started_add  n                     add n to started_today; sets day to today (UTC) and
                                     resets started_today first when the day changed
  reviewed     {"<issue>": "<sha>"}  set reviewed_sha on that running entry (after a PASS)
  held_add     [{issue, not_before, deps}]   add to held (replaces an entry for the same issue);
                                     not_before YYYY-MM-DD or YYYY-MM-DDTHH:MM:SSZ, deps integers
                                     or "owner/name#n" strings (another repository)
  held_remove  [issue numbers]       drop those entries from held
  queued_add   [{issue, not_before, ...}]    add to queued (replaces an entry for the same issue);
                                     not_before required, YYYY-MM-DDTHH:MM:SSZ
  queued_remove [issue numbers]      drop those entries from queued
  known_add    [issue numbers]       add to the known list when missing
  set          {key: value}          set keys in the state block (last_id, fix_rounds, ...);
                                     unreadable: "<issue>:<owner/name#n>" strings, at most 200
  lines        {prefix: new line}    replace the first body line that starts with prefix
                                     (Settings and Priority lines, for example "MAX_SESSIONS:");
                                     table rows and the board-state line are never touched.
                                     A Settings line also sets its state key (MAX_SESSIONS: max,
                                     STOP: stop, STUCK_MINUTES, DIGEST_MINUTES, POLL_MINUTES),
                                     after set, so the board line wins
  needs        [lines]               rewrite the "## Needs you" section, one "- " line each (none:
                                     "Nothing needs you."). Prints NEEDS:send when a day has not been
                                     sent yet (needs_day) or a line is new; needs_hash records the section.
"""
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys

REPO_NAME = re.compile(r"[A-Za-z0-9._-]+/[A-Za-z0-9._-]+")


def repo_name(v):
    """owner/name with no . or .. part."""
    return isinstance(v, str) and REPO_NAME.fullmatch(v) is not None and all(p not in (".", "..") for p in v.split("/"))


ROW_ITEM = r"(?:[\w.-]+/[\w.-]+)?#"
EMPTY_ROW = "| (none) | Nothing running | - | - |"
ROW = re.compile(r"^\| \[([\w-]+)\]\([^)]*\) \| \[" + ROW_ITEM + r"(\d+) ")
STATE = re.compile(r"^<!-- board-state (\{.*\}) -->$", re.M)
CONFIG_KEYS = {
    "repo", "tracker", "board", "ownerLogin", "ownerName", "dispatcherPrefix", "footer", "botPrefix", "botAllowed",
    "labels", "neverPick", "notBefore", "trackers", "ideas", "extraNever", "models", "childPrompt",
    "validator", "limits", "acceptedRed", "deploy", "productionCheck", "reply", "picker", "rulesDoc", "notify", "handoverTokens",
}


SUB_KEYS = {
    "labels": {"owner", "held", "parked", "task", "epic"}, "picker": {"command"},
    "deploy": {"workflowId", "skipBuildSeconds", "quietSeconds", "maxWaitSeconds", "threadsPath"},
}


def check_keys(v, top=True):
    if isinstance(v, dict):
        for k, x in v.items():
            if top and k not in CONFIG_KEYS:
                raise SystemExit(f"unknown config key {k}")
            if str(k).lower().startswith("allow"):
                raise SystemExit(f"unknown config key {k}")
            if top and k in SUB_KEYS and isinstance(x, dict):
                for sub in x:
                    if sub not in SUB_KEYS[k] and not str(sub).lower().startswith("allow"):
                        raise SystemExit(f"unknown config key {k}.{sub}")
            check_keys(x, False)
    elif isinstance(v, list):
        for x in v:
            check_keys(x, False)


def config():
    path = os.environ.get("DISPATCHER_CONFIG") or "./.claude/dispatcher-board.json"
    with open(path) as f:
        cfg = json.load(f)
    if not isinstance(cfg, dict):
        raise SystemExit(f"{path} is not a JSON object")
    check_keys(cfg)
    if "notify" in cfg and cfg["notify"] not in ("label", "workflow", "none"):
        raise SystemExit("ERR:config notify")
    if not cfg.get("repo"):
        raise SystemExit(f"no repo in {path}")
    return cfg


def check_private(name):
    """One GET of repos/<name>. A tracker that is not private, or a read that fails, is refused."""
    if not repo_name(name):
        raise SystemExit("ERR:config tracker")
    try:
        out = subprocess.run([os.environ.get("GH", "gh"), "api", f"repos/{name}"], capture_output=True, text=True,
                             timeout=120, stdin=subprocess.DEVNULL, check=True).stdout
        info = json.loads(out)
    except (OSError, subprocess.SubprocessError, ValueError):
        raise SystemExit("ERR:gh tracker")
    if not isinstance(info, dict):
        raise SystemExit("ERR:gh tracker")
    if info.get("private") is False:
        raise SystemExit("ERR:public-tracker")


def cell(text):
    return text_line(text).replace("|", "\\|")


def text_line(text):
    return str(text).replace("<", "&lt;").replace("\n", " ")


DAY = re.compile(r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}:\d{2}Z)?$")
STAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
# Settings line prefix -> state key; STOP is yes/no, the rest whole numbers of at least 1.
SETTING_KEYS = {"MAX_SESSIONS:": "max", "STOP:": "stop", "STUCK_MINUTES:": "stuck_minutes",
                "DIGEST_MINUTES:": "digest_minutes", "POLL_MINUTES:": "poll_minutes"}


def now_stamp():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def setting_value(prefix, text):
    """The state value a Settings line carries, or a refusal that does not echo the text."""
    value = text[len(prefix):].strip() if text.startswith(prefix) else ""
    if prefix == "STOP:" and value in ("yes", "no"):
        return value == "yes"
    if prefix != "STOP:" and re.fullmatch(r"[0-9]{1,6}", value) and int(value) >= 1:
        return int(value)
    raise SystemExit(f"lines: {prefix} needs a value the board can read")


def is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


REF = re.compile(r"[A-Za-z0-9._-]+/[A-Za-z0-9._-]+#[1-9][0-9]{0,6}")
UNREAD = re.compile(r"[0-9]{1,9}:(.*)")


def is_ref(v):
    """owner/name#n: no . or .. part in the repository name, issue number 1 to 7 digits."""
    return isinstance(v, str) and REF.fullmatch(v) is not None \
        and all(part not in (".", "..") for part in v.split("#")[0].split("/"))


def is_unreadable(v):
    m = UNREAD.fullmatch(v) if isinstance(v, str) else None
    return m is not None and is_ref(m.group(1))


def check_hold_specs(spec):
    unread = spec.get("set", {}).get("unreadable")
    if unread is not None and not (isinstance(unread, list) and len(unread) <= 200 and all(is_unreadable(u) for u in unread)):
        raise SystemExit("set.unreadable must be a list of <issue>:<owner/name#n> strings, at most 200")
    for key in ("remove", "finished", "reported_add", "known_add"):
        if not all(is_int(n) for n in spec.get(key, [])):
            raise SystemExit(f"{key}: issue numbers must be integers")
    for key in ("stuck_minutes", "digest_minutes"):
        if key in spec.get("set", {}) and not (is_int(spec["set"][key]) and spec["set"][key] >= 1):
            raise SystemExit(f"set.{key} must be a whole number of minutes, at least 1")
    for key in ("held", "queued"):
        if not all(is_int(n) for n in spec.get(f"{key}_remove", [])):
            raise SystemExit(f"{key}_remove: issue numbers must be integers")
        for e in spec.get(f"{key}_add", []):
            if not isinstance(e, dict) or not is_int(e.get("issue")):
                raise SystemExit(f"{key}_add: every entry needs an integer issue")
    for e in spec.get("held_add", []):
        if "not_before" in e and not (isinstance(e["not_before"], str) and DAY.match(e["not_before"])):
            raise SystemExit("held_add: not_before must be YYYY-MM-DD or YYYY-MM-DDTHH:MM:SSZ")
        if "deps" in e and not (isinstance(e["deps"], list) and all(is_int(d) or is_ref(d) for d in e["deps"])):
            raise SystemExit("held_add: deps must be a list of integer issue numbers or owner/name#n strings")
    for e in spec.get("queued_add", []):
        if not (isinstance(e.get("not_before"), str) and STAMP.match(e["not_before"])):
            raise SystemExit("queued_add: not_before is required as YYYY-MM-DDTHH:MM:SSZ")
    if not all(is_int(n) for n in spec.get("wait_remove", [])):
        raise SystemExit("wait_remove: issue numbers must be integers")
    for e in spec.get("wait_add", []):
        if not (isinstance(e, dict) and is_int(e.get("issue")) and isinstance(e.get("what"), str) and e["what"].strip()
                and isinstance(e.get("due"), str) and STAMP.match(e["due"])):
            raise SystemExit("wait_add: every entry needs an integer issue, a what text and due as YYYY-MM-DDTHH:MM:SSZ")
        if "set" in e and not (isinstance(e["set"], str) and STAMP.match(e["set"])):
            raise SystemExit("wait_add: set must be YYYY-MM-DDTHH:MM:SSZ")
    if not (isinstance(spec.get("needs", []), list) and all(isinstance(t, str) for t in spec.get("needs", []))):
        raise SystemExit("needs must be a list of strings")


NEEDS_HEAD = "## Needs you"
NEEDS_NONE = "Nothing needs you."
BREAKS = ("## ", "Health (", "<!-- board-state")


def needs_span(lines):
    """(start, end) of the Needs you section, or None: from its heading to the next heading, Health line or state block."""
    start = next((i for i, line in enumerate(lines) if line == NEEDS_HEAD), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith(BREAKS)), len(lines))
    return start, end


def item_link(a, tracker):
    """The Work cell: #n linking into the tracker, or owner/name#n linking into the item's own repository."""
    other = a.get("repo")
    if other is not None and not repo_name(other):
        raise SystemExit("add: repo must be owner/name")
    if other and other.lower() != tracker.lower():
        return f"[{other}#{a['issue']} {cell(a['title'])}](https://github.com/{other}/issues/{a['issue']})"
    return f"[#{a['issue']} {cell(a['title'])}](https://github.com/{tracker}/issues/{a['issue']})"


def edit(body, spec, tracker):
    check_hold_specs(spec)
    m = STATE.search(body)
    if not m:
        raise SystemExit("no <!-- board-state {...} --> block in the body")
    st = json.loads(m.group(1))
    st.setdefault("running", [])
    st.setdefault("known", [])
    st.setdefault("started_today", 0)
    st.pop("daily_cap", None)  # Retired: the owner asked for no day cap (#173). The next edit drops a leftover.
    remove = set(spec.get("remove", [])) | set(spec.get("finished", []))
    states = spec.get("state", {})

    out, removed_at, used, from_lines = [], None, set(), {}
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
                parts[-1] = cell(states[str(n)]) + " |"
                line = " | ".join(parts)
        if "health" in spec and line.startswith("Health ("):
            line = text_line(spec["health"])
        elif not line.startswith("|") and "<!-- board-state" not in line:
            for prefix, text in spec.get("lines", {}).items():
                if prefix not in used and line.startswith(prefix):
                    used.add(prefix)
                    line = text_line(text)
                    if prefix in SETTING_KEYS:
                        from_lines[SETTING_KEYS[prefix]] = setting_value(prefix, line)
                    break
        out.append(line)

    st["running"] = [r for r in st["running"] if r["issue"] not in remove]
    new_rows = []
    for a in spec.get("add", []):
        s = a["session"]
        new_rows.append(
            f"| [{s}](https://claude.ai/code/{s}) | {item_link(a, tracker)} "
            f"({cell(a['why'])}) | {cell(a['model'])} | {cell(a['state'])} |"
        )
        entry = {"issue": a["issue"], "branch": a["branch"], "session": s,
                 "model": a["model"].lower(), "started": a["started"]}
        if a.get("repo") and a["repo"].lower() != tracker.lower():
            entry["repo"] = a["repo"]  # poll.sh reads that item, not the tracker's
        st["running"].append(entry)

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
    st.update(from_lines)
    if "health" in spec:
        st["last_poll"] = now_stamp()
    if "wait_add" in spec or "wait_remove" in spec:
        drop = set(spec.get("wait_remove", [])) | {e["issue"] for e in spec.get("wait_add", [])}
        st["waits"] = [w for w in st.get("waits", []) if w["issue"] not in drop] + [
            {"issue": e["issue"], "what": text_line(e["what"]), "set": e.get("set", now_stamp()), "due": e["due"]}
            for e in spec.get("wait_add", [])]
    if "started_add" in spec:
        today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
        if st.get("day") != today:
            st["day"], st["started_today"] = today, 0
        st["started_today"] += spec["started_add"]
    for issue, sha in spec.get("reviewed", {}).items():
        hit = [r for r in st["running"] if str(r["issue"]) == str(issue)]
        if not hit:
            raise SystemExit(f"reviewed: issue {issue} is not running")
        for r in hit:
            r["reviewed_sha"] = sha
    for key in ("held", "queued"):
        drop = set(spec.get(f"{key}_remove", [])) | {e["issue"] for e in spec.get(f"{key}_add", [])}
        st[key] = [e for e in st.get(key, []) if e["issue"] not in drop] + list(spec.get(f"{key}_add", []))
    for k in spec.get("known_add", []):
        if k not in st["known"]:
            st["known"].append(k)
    if "finished" in spec:
        done = spec["finished"]
        st["finished"] = [n for n in st.get("finished", []) if n not in done] + done
    if "reported_add" in spec:
        st["finished"] = [n for n in st.get("finished", []) if n not in spec["reported_add"]]
        st.pop("reported", None)
        st["last_digest"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    send = False
    if "needs" in spec:
        today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
        old = body.split("\n")
        found = needs_span(old)
        was = {line for line in old[found[0]:found[1]] if line.startswith("- ")} if found else set()
        rendered = [f"- {text_line(t)}" for t in spec["needs"]]
        block = [NEEDS_HEAD, ""] + (rendered or [NEEDS_NONE]) + [""]
        span = needs_span(out)
        if span is None:
            span = next(((i, i) for i, line in enumerate(out) if line.startswith(BREAKS)), (len(out), len(out)))
        out[span[0]:span[1]] = block
        send = bool(rendered) and (st.get("needs_day") != today or any(line not in was for line in rendered))
        if send:
            st["needs_day"] = today
        st["needs_hash"] = hashlib.sha256("\n".join(rendered).encode()).hexdigest()[:16]
    new = "\n".join(out).replace(m.group(0), "<!-- board-state " + json.dumps(st, separators=(",", ":")) + " -->")
    return new, st, send


def main(argv):
    if len(argv) != 4:
        raise SystemExit(__doc__)
    with open(argv[1]) as f:
        spec = json.load(f)
    with open(argv[2]) as f:
        body = f.read()
    cfg = config()
    if "tracker" in cfg:
        check_private(cfg["tracker"])
    tracker = cfg.get("tracker", cfg["repo"])
    if not repo_name(tracker):
        raise SystemExit("ERR:config tracker")
    new, st, send = edit(body, spec, tracker)
    with open(argv[3], "w") as f:
        f.write(new)
    print(len(st["running"]), "running", st["started_today"])
    if send:
        print("NEEDS:send")


if __name__ == "__main__":
    main(sys.argv)
