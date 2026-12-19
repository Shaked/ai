#!/usr/bin/env python3
"""Start a child, validator or planner: print its model, effort, the board row and the filled prompt.

Read only: the one network use is `gh api` (GET). Standard library only. Run with `python3 -I`.
Usage: launch.py <role> <issue> [--branch NAME] [--sha SHA] [--after N | --consult URL] [--runtime codex]
Config: $DISPATCHER_CONFIG (default .claude/dispatcher-board.json); role table: $STACK_CONFIG (default .claude/stack.json).
The item and the board come from "tracker" (default: repo). A config that sets tracker must name a private repository.
Refusals print one fixed line, ERR:<reason>, and exit 1. Errors never echo a typed argument.
"""

import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys

SKILL = Path(__file__).resolve().parents[1]
ROLES = ("child", "validator", "planner")
TEMPLATES = {"child": "templates/child-prompt.md", "validator": "templates/validator-prompt.md",
             "planner": "templates/planner-prompt.md"}
FLAGS = ("--branch", "--sha", "--after", "--consult", "--runtime")
PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")
CONSULT = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/(?:issues|pull)/\d+#issuecomment-\d+")
LINKED = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)|(?<![\w./-])([\w.-]+/[\w.-]+)#\d+")
NOT_OWNERS = {"orgs", "settings", "apps", "user-attachments", "users", "enterprises", "marketplace", "sponsors",
              "topics", "collections", "features", "notifications", "search", "explore", "login", "new", "join",
              "organizations", "trending", "codespaces", "dashboard", "about", "security"}
CHILD_RULES = ('Launch rules, added to every child prompt: do not use a question tool, sleep, poll or schedule wake-ups, '
               'or call send_message or add_repo. Write only in your clone and scratch directory. SPEC, FIX: and DECISION: '
               'comments on the issue bind you; re-read them before each push. If you are stuck, comment "## Blocked on you" '
               "with the reason and the owner's next step, then end with BLOCKED <what>, <what would unblock>")


def refuse(code):
    print(f"ERR:{code}")
    sys.exit(1)


def load(path):
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def gh(path):
    """GET through gh api, every page. A list comes back as one flat list, an object as the object, None on failure."""
    try:
        out = subprocess.run([os.environ.get("GH", "gh"), "api", "--paginate", path], capture_output=True, text=True,
                             timeout=120, stdin=subprocess.DEVNULL, check=True).stdout.strip()
        decoder, values, pos = json.JSONDecoder(), [], 0
        while pos < len(out):
            value, pos = decoder.raw_decode(out, pos)
            values.append(value)
            pos = len(out) - len(out[pos:].lstrip())
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    if len(values) == 1 and isinstance(values[0], dict):
        return values[0]
    if all(isinstance(v, list) for v in values):
        return [item for page in values for item in page]
    return None


def parse(argv):
    opts, positional, i = {}, [], 0
    while i < len(argv):
        arg = argv[i]
        if arg in FLAGS:
            if i + 1 >= len(argv) or argv[i + 1].startswith("--") or arg[2:] in opts:
                refuse("usage")
            opts[arg[2:]] = argv[i + 1]
            i += 2
        elif arg.startswith("--"):
            refuse("usage")
        else:
            positional.append(arg)
            i += 1
    if len(positional) != 2:
        refuse("usage")
    return positional, opts


def resolve(role, runtime, cfg, stack, record):
    """Tier, effort and model for the role. A child on its fallback tier needs the record (--after or --consult)."""
    spec = (stack.get("roles") or {}).get(role) if isinstance(stack.get("roles"), dict) else None
    if not isinstance(spec, dict) or not isinstance(spec.get("effort"), str):
        refuse("stack role")
    models = cfg.get("models", {})
    if not isinstance(models, dict):
        refuse("config models")
    fallback = spec.get("fallback")
    tier = fallback if record else models.get(role, spec.get("tier"))
    if record and not isinstance(fallback, str):
        refuse("no fallback tier")
    if not record and isinstance(fallback, str) and tier == fallback:
        refuse("escalation")
    names = (stack.get("tiers") or {}).get(tier) if isinstance(tier, str) and isinstance(stack.get("tiers"), dict) else None
    if not isinstance(names, dict) or not isinstance(names.get(runtime), str):
        refuse("tier")
    return tier, spec["effort"], names[runtime]


def board_state(repo, board):
    body = gh(f"repos/{repo}/issues/{board}")
    match = re.search(r"<!-- board-state (.*) -->", (body or {}).get("body") or "") if isinstance(body, dict) else None
    try:
        state = json.loads(match.group(1)) if match else None
    except ValueError:
        return None
    return state if isinstance(state, dict) else None


def board_max(state):
    """The board's max as poll.sh clamps it: 5 when absent (null or false too), else a whole number from 1 to 10. None when not a number."""
    value = state.get("max")
    if value is None or value is False:
        return 5
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return min(10, max(1, math.floor(value)))


def never_list(extra):
    """SKILL.md section 2, each bullet as a "Never ..." sentence, then the host's extraNever lines."""
    text = (SKILL / "SKILL.md").read_text()
    section = re.search(r"^## 2\. .*?\n(.*?)^## 3\.", text, re.M | re.S)
    bullets = re.findall(r"^- (.+)$", section.group(1), re.M) if section else []
    if not bullets:
        refuse("skill never list")
    return " ".join(["Never " + b[0].lower() + b[1:] for b in bullets] + extra)


def linked_repos(body, *exclude):
    """Other repositories the issue links (a GitHub URL or owner/name#N), in order, each once, never an excluded one."""
    found = []
    for url_name, short_name in LINKED.findall(body or ""):
        name = (url_name or short_name).rstrip(".").removesuffix(".git")
        if name.split("/")[0].lower() in NOT_OWNERS:
            continue
        if name.lower() not in [x.lower() for x in exclude] and name.lower() not in [seen.lower() for seen in found]:
            found.append(name)
    return found


def pr_counts_command(branch):
    """The command that prints the branch's size, relative to the working directory when the skill lives there."""
    path = (SKILL / "scripts/pr-counts.py").resolve()
    relative = os.path.relpath(path)
    return f"`python3 -I {path.as_posix() if relative.startswith('..') else relative} {branch}`"


def fill(text, values):
    missing = []

    def sub(match):
        if match.group(1) in values:
            return values[match.group(1)]
        missing.append(match.group(1))
        return match.group(0)

    out = PLACEHOLDER.sub(sub, text)
    if missing:
        refuse(f"unfilled {missing[0]}")
    return out


def main(argv):
    (role, raw_issue), opts = parse(argv)
    if role not in ROLES:
        refuse("role")
    if not re.fullmatch(r"[1-9][0-9]*", raw_issue):
        refuse("issue")
    issue, runtime = int(raw_issue), opts.get("runtime", "claude")
    if runtime not in ("claude", "codex"):
        refuse("runtime")
    if "after" in opts and "consult" in opts:
        refuse("usage")
    record = None
    if "after" in opts:
        if not re.fullmatch(r"[0-9]+", opts["after"]) or int(opts["after"]) < 2:
            refuse("after")
        record = f"after {int(opts['after'])}"
    elif "consult" in opts:
        if not CONSULT.fullmatch(opts["consult"]):
            refuse("consult")
        record = f"consult {opts['consult']}"
    if record and role != "child":
        refuse("escalation")
    if "sha" in opts and (role != "validator" or not re.fullmatch(r"[0-9a-f]{40}", opts["sha"])):
        refuse("sha")
    branch = opts.get("branch", f"claude/task-{issue}")
    if not re.fullmatch(r"[\w./-]+", branch) or ".." in branch:
        refuse("branch")

    cfg = load(os.environ.get("DISPATCHER_CONFIG") or ".claude/dispatcher-board.json")
    if cfg is None:
        refuse("config file")
    repo, board = cfg.get("repo"), cfg.get("board")
    if not isinstance(repo, str) or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        refuse("config repo")
    tracker = cfg.get("tracker", repo)
    if not isinstance(tracker, str) or not re.fullmatch(r"[\w.-]+/[\w.-]+", tracker) or {".", ".."} & set(tracker.split("/")):
        refuse("config tracker")
    if not isinstance(board, int) or isinstance(board, bool):
        refuse("config board")
    stack = load(os.environ.get("STACK_CONFIG") or ".claude/stack.json")
    if stack is None:
        refuse("stack file")
    tier, effort, model = resolve(role, runtime, cfg, stack, record)

    labels = cfg.get("labels") if isinstance(cfg.get("labels"), dict) else {}
    owner = labels.get("owner", "owner")
    extra = cfg.get("extraNever", [])
    if not isinstance(extra, list) or not all(isinstance(line, str) for line in extra):
        refuse("config extraNever")
    if "tracker" in cfg:  # one GET; a tracker that is not private is refused
        info = gh(f"repos/{tracker}")
        if not isinstance(info, dict):
            refuse("gh tracker")
        if info.get("private") is not True:  # fails closed: missing, null or any other value is refused
            refuse("public-tracker")
    item = gh(f"repos/{tracker}/issues/{issue}")
    if not isinstance(item, dict):
        refuse("gh issue")
    if owner in [label.get("name") for label in item.get("labels") or [] if isinstance(label, dict)]:
        refuse("owner label")
    title = item.get("title") if isinstance(item.get("title"), str) else ""
    goal = re.search(r"^## Goal\s*\n(.+?)(?:\n\s*\n|\n## |\Z)", item.get("body") or "", re.M | re.S)
    goal = " ".join(goal.group(1).split()) if goal else title
    attach = linked_repos(item.get("body"), repo, tracker)

    pr_number, head = "", ""
    if role == "validator":
        state = board_state(tracker, board)
        if state is None:
            refuse("board state")
        rows = [row for row in state.get("running") or [] if isinstance(row, dict) and row.get("issue") == issue]
        if not rows or not isinstance(rows[0].get("branch"), str):
            refuse("not running")
        branch = rows[0]["branch"]
        pulls = gh(f"repos/{repo}/pulls?state=open&head={repo.split('/')[0]}:{branch}&per_page=100")
        open_pulls = [pull for pull in pulls or [] if isinstance(pull, dict) and pull.get("state") == "open"]
        if not open_pulls:
            refuse("no open pull request")
        head = (open_pulls[0].get("head") or {}).get("sha")
        if not isinstance(head, str) or not isinstance(open_pulls[0].get("number"), int):
            refuse("gh pull")
        pr_number = str(open_pulls[0]["number"])
        if "sha" in opts and opts["sha"] != head:
            refuse("stale sha")

    rules_doc = cfg.get("rulesDoc") if isinstance(cfg.get("rulesDoc"), str) and cfg.get("rulesDoc") else "AGENTS.md"
    checks = (cfg.get("validator") or {}).get("extraChecks", []) if isinstance(cfg.get("validator"), dict) else []
    reds = []
    for red in cfg.get("acceptedRed") or []:
        if isinstance(red, str):
            reds.append(red)
        elif isinstance(red, dict) and isinstance(red.get("name"), str):
            # A conclusion-qualified entry keeps its conclusion: the exception covers that conclusion only.
            conclusion = red.get("conclusion")
            reds.append(f"{red['name']} ({conclusion})" if isinstance(conclusion, str) and conclusion else red["name"])
    limits = cfg.get("limits") if isinstance(cfg.get("limits"), dict) else {}
    same_repo = tracker.lower() == repo.lower()
    values = {
        "issue": str(issue), "title": title, "goal": goal, "branch": branch, "repo": repo, "tracker": tracker, "board": str(board),
        "issue_ref": f'Write "Part of #{issue}", never "Closes".' if same_repo else 'Never write "Closes".',
        "tracker_ref": "" if same_repo else f" in {tracker}",
        "owner_label": owner, "limits": ", ".join(limits) or "the host limits", "rules_doc": rules_doc,
        "changelog_rule": f"the host rules in {rules_doc}", "precommit_command": "the checks in validator.extraChecks",
        "extra_checks": " ".join(c.rstrip(".") + "." for c in checks if isinstance(c, str)),
        "accepted_red": ", ".join(reds) or "none", "build_checklist": (SKILL / "references/build-checklist.md").read_text().strip(),
        "clone_path": os.getcwd(), "pr": pr_number, "sha": head, "never_list": never_list(extra),
        "extra_never": " ".join(extra), "pr_counts": pr_counts_command(branch),
    }
    if role == "planner":  # the session cap has one source: the board state's max
        state = board_state(tracker, board)
        if state is None:
            refuse("board state")
        cap = board_max(state)
        if cap is None:
            refuse("board max")
        values["max"] = str(cap)
    prompt = cfg.get("childPrompt") if role == "child" else None
    if not isinstance(prompt, str) or not prompt:
        prompt = (SKILL / TEMPLATES[role]).read_text()
    filled, escalation = fill(prompt, values), record or "none"
    if role == "child":
        filled = f"{filled}\n\n{CHILD_RULES}"
    print(f"role: {role}\nissue: {issue}\ntier: {tier}\nmodel: {model}\neffort: {effort}\nruntime: {runtime}")
    print(f"escalation: {escalation}")
    if pr_number:
        print(f"pull request: {pr_number} at {head}")
    print(f"row: {role} {tier} {model} effort {effort} escalation {escalation}")
    if not same_repo:
        print(f"ATTACH: {tracker}")
    for name in attach:
        print(f"ATTACH: {name}")
    print("--- prompt ---")
    print(filled)


if __name__ == "__main__":
    main(sys.argv[1:])
