"""Stack config: init | set | check | update | requires | render-rule | session | start-dispatcher | agents-md | export. Stdlib only, no network. Run with python3 -I."""

import argparse
import glob
import io
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import zipfile

KEYS = ("repo", "ownerLogin", "ownerName", "footer", "roles", "tiers", "telegram")
OPTIONAL = ("reply", "members", "stackVersion", "assistants")
ASSISTANT_ROLES = ("poll", "status", "notify", "audit")  # never child, validator or merge
ALIASES = {"telegram-updates": "owner-updates"}  # removed with the shim in 0.3.0
RUNTIMES = ("claude", "codex")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
ROLES = {
    "poll": {"tier": "small", "effort": "low"},
    "child": {"tier": "small", "effort": "high", "fallback": "medium"},
    "validator": {"tier": "high", "effort": "high"},
    "planner": {"tier": "high", "effort": "high"},
    "consult": {"tier": "high", "effort": "high"},
    "design": {"tier": "design", "effort": "high"},
}
TIERS = {
    "small": {"claude": "haiku", "codex": "Luna"},
    "medium": {"claude": "sonnet", "codex": "Terra"},
    "high": {"claude": "opus", "codex": "Sol"},
    "design": {"claude": "fable", "codex": "Sol"},
}
WORD = re.compile(r"^[A-Za-z0-9-]+$")
# Model-id and secret shapes, built from parts.
IDLIKE = re.compile(
    "|".join(
        [
            "cl" + r"aude-(?:\d|[a-z]+-\d)", "g" + r"pt-\d", r"\bs" + r"k-[A-Za-z0-9_-]{20,}",
            r"\d{8,10}:[A-Za-z0-9_-]{30,}", "x" + r"ox[bap]-", "-" + r"100\d{9,13}\b", "gh" + r"[pousr]_", "session" + "_01",
        ]
    ),
    re.I,
)
TEXT_KEYS = ("repo", "ownerLogin", "ownerName", "footer")
KINDS = ("needs-you", "incident", "handoff", "status", "deploy", "preview", "alert")
RULES = {"claude": ".claude/rules/stack-models.md", "codex": ".agents/stack-models.md"}
READ_ERR = "ERR:config unreadable"
STACK_JSON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "stack.json")
REPO, MARKET, IGNORE = "Shaked/ai", "shaked-plugins", ".claude/worktrees/"
TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "templates", "cloud-plugins.sh")
START = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "templates", "start-dispatcher.md")
BOARD_SCRIPTS = ("poll.sh", "board-edit.py", "merge-at-sha.sh")
BOARD_CONFIG = "dispatcher-board.json"
REPO_NAME = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
SKILL_DIR = re.compile(r"^/[A-Za-z0-9._/+~-]*$")
BLANKS = re.compile(r"(?:[ \t]*\r?\n)*")
FIRST_LINE = "Requires the stack and its required skills."
VIRTUAL = ("/proc", "/sys")  # their files report as regular files but are not text
QUIET = ("set", "update", "start-dispatcher", "agents-md", "export")  # a command word anywhere: argparse must not echo a typed word
ASSISTANT_TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "templates", "assistant-skill.txt")
ASSISTANT_READ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assistant-read.py")
EXPORT_WORDS = ("hook", "sessionstart", "pretooluse", "bash(", "mcp__", "send_later", "${", "<skill dir>", "agents.md")
PLACEHOLDERS = ("<folder>", "<role>", "<assistant>", "<command>")  # the template's own slots; a rendered skill keeps none
TIER_NAMES = re.compile(r"\b(?:" + "|".join(sorted({n for t in TIERS.values() for n in t.values()}, key=len, reverse=True)) + r")\b", re.I)
EXPORT_FILES = re.compile(r"^stack-(?:poll|status|notify|audit)/(?:SKILL\.md|scripts/[A-Za-z0-9._-]+\.py)$")
HOOK_COMMAND = 'bash "$CLAUDE_PROJECT_DIR/scripts/cloud-plugins.sh"'
HOOK = {"matcher": "startup|resume", "hooks": [{"type": "command", "command": HOOK_COMMAND, "timeout": 180}]}


def defaults(args):
    return {
        "repo": args.repo, "ownerLogin": args.owner_login, "ownerName": args.owner_name,
        "footer": args.footer, "roles": {r: dict(v) for r, v in ROLES.items()},
        "tiers": {k: dict(v) for k, v in TIERS.items()}, "telegram": {"enabled": bool(args.telegram)},
        "stackVersion": member_versions(),
    }


def fail(message):
    print(message, file=sys.stderr)
    return 1


def init(args):
    if os.path.exists(args.path):
        have = load(args.path, quiet=True)
        missing = [k for k in KEYS if not isinstance(have, dict) or k not in have]
        return fail(f"ERR:exists {args.path}; not overwritten; missing keys: {', '.join(missing) or 'none'}")
    cfg = defaults(args)
    try:
        data = (json.dumps(cfg, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        os.makedirs(os.path.dirname(os.path.abspath(args.path)), exist_ok=True)
        with open(args.path, "xb") as f:
            f.write(data)
    except (OSError, ValueError):
        return fail("ERR:config not writable")
    print(f"wrote {args.path}")
    print(apps_line(cfg, args.path))
    return 0


def repo_ok(value):
    """owner/name, the repository pattern the dispatcher reads, with no . or .. part."""
    return isinstance(value, str) and REPO_NAME.fullmatch(value) is not None \
        and all(part not in (".", "..") for part in value.split("/"))


def board_path(path):
    """The dispatcher board config beside the stack config (.claude/dispatcher-board.json by default)."""
    return os.path.join(os.path.dirname(os.path.abspath(path)), BOARD_CONFIG)


def skip_ws(text, i):
    while i < len(text) and text[i] in " \t\r\n":
        i += 1
    return i


def top_value_span(text, key):
    """(start, end) of the last top-level value of key in the JSON object text (already valid JSON), or None."""
    dec, found, i = json.JSONDecoder(), None, skip_ws(text, 0) + 1
    i = skip_ws(text, i)
    while i < len(text) and text[i] != "}":
        name, i = dec.raw_decode(text, i)
        i = skip_ws(text, i) + 1  # the colon
        start = skip_ws(text, i)
        _, i = dec.raw_decode(text, start)
        if name == key:
            found = (start, i)
        i = skip_ws(text, i)
        i = skip_ws(text, i + 1) if i < len(text) and text[i] == "," else i
    return found


def board_repo_bytes(path, repo):
    """The board config bytes with only its repo value changed, or None when the file is absent or not a JSON object."""
    raw = read_bytes_or_none(board_path(path))
    try:
        text = raw.decode("utf-8") if raw is not None else None
        data = json.loads(text) if text is not None else None
    except ValueError:  # UnicodeDecodeError is a ValueError
        return None
    if not isinstance(data, dict):
        return None
    value = json.dumps(repo, ensure_ascii=False)
    span = top_value_span(text, "repo")
    if span:
        new = text[:span[0]] + value + text[span[1]:]
    else:
        brace = text.index("{") + 1  # the object's own brace: only whitespace comes before it
        new = text[:brace] + ' "repo": ' + value + ("," if data else "") + text[brace:]
    try:
        if json.loads(new).get("repo") != repo:
            return None
    except ValueError:
        return None
    return new.encode("utf-8")


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def apps_line(cfg, path):
    """The one line the apps list (dependency tool, part a) stores: repo, board, members, stackVersion."""
    raw = read_bytes_or_none(board_path(path))
    try:
        board = json.loads(raw.decode("utf-8")).get("board") if raw is not None else None
    except (ValueError, AttributeError):
        board = None
    members = cfg.get("members", [])
    entry = {
        "repo": cfg.get("repo"),
        "board": board if is_int(board) else None,
        "members": [member_name(n) for n in members] if isinstance(members, list) else [],
        "stackVersion": cfg.get("stackVersion", {}),
    }
    return "APPS " + json.dumps(entry, separators=(",", ":"), ensure_ascii=False)


def load(path, quiet=False):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
        if isinstance(data, dict):
            problems(data)  # deep nesting -> RecursionError here -> unreadable
            return data
        raise ValueError("not an object")
    except (OSError, ValueError, RecursionError):  # UnicodeDecodeError is a ValueError
        if not quiet:
            print(READ_ERR, file=sys.stderr)
        return None


def allow_keys(node):
    if isinstance(node, dict):
        for k, v in node.items():
            if str(k).lower().startswith("allow"):
                yield k
            yield from allow_keys(v)
    elif isinstance(node, list):
        for v in node:
            yield from allow_keys(v)


def strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, (int, float)) and not isinstance(node, bool):
        yield str(node)
    elif isinstance(node, dict):
        for k, v in node.items():
            yield str(k)
            yield from strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from strings(v)


def reply_ok(key, value):
    if key == "hook":
        return type(value) is bool
    return key in ("max_words", "max_lines") and type(value) is int and value >= 1 and (key != "max_words" or value <= 400)


def role_problems(role, spec, tiers):
    if not isinstance(spec, dict):
        return [f"roles.{role}"]
    out = [f"roles.{role}.{k}" for k in spec if k not in ("tier", "effort", "fallback")]
    out += [f"roles.{role}.{k} missing" for k in ("tier", "effort") if k not in spec]
    for key in ("tier", "fallback"):
        name = spec.get(key)
        if key in spec and not (isinstance(name, str) and WORD.match(name)):
            out.append(f"roles.{role}.{key}")
        elif isinstance(name, str) and name not in tiers:
            out.append(f"roles.{role}->{name}")
    if spec.get("effort") not in EFFORTS:
        out.append(f"roles.{role}.effort")
    return out


def stack_members():
    data = read_json(STACK_JSON)
    items = data.get("members") if isinstance(data, dict) else None
    return [m for m in items if isinstance(m, dict) and isinstance(m.get("name"), str)] if isinstance(items, list) else []


def optional_members():
    return [m["name"] for m in stack_members() if not m.get("required")]


def member_name(name):
    return ALIASES.get(name, name) if isinstance(name, str) else name


def assistant_name(name):
    return isinstance(name, str) and len(name) <= 32 and WORD.fullmatch(name) is not None


def assistant_roles(roles):
    return isinstance(roles, list) and bool(roles) and all(isinstance(r, str) and r in ASSISTANT_ROLES for r in roles) and len(set(roles)) == len(roles)


def assistant_problems(value):
    """`assistants`: each name maps to unique roles; at most one assistant holds poll. Names and roles are never echoed."""
    if not isinstance(value, dict) or not value or not all(assistant_name(n) and assistant_roles(r) for n, r in value.items()):
        return ["assistants"]
    return ["assistants poll"] if sum("poll" in r for r in value.values()) > 1 else []


def problems(cfg):
    if not isinstance(cfg, dict):
        return ["config"]
    out = ["unknown key" for k in cfg if k not in KEYS + OPTIONAL] + ["allow key" for _ in allow_keys(cfg)]
    out += [k for k in KEYS if k not in cfg]
    out += [f"{k} type" for k in TEXT_KEYS if k in cfg and not isinstance(cfg[k], str)]
    reply = cfg.get("reply", {})
    if not isinstance(reply, dict) or not all(reply_ok(k, v) for k, v in reply.items()):
        out.append("reply")
    chosen, optional = cfg.get("members", []), optional_members()
    if isinstance(chosen, list):
        chosen = [member_name(n) for n in chosen]
    if not (isinstance(chosen, list) and all(isinstance(n, str) and n in optional for n in chosen) and len(set(chosen)) == len(chosen)):
        out.append("members")
    tele = cfg.get("telegram")
    if "telegram" in cfg and (not isinstance(tele, dict) or not isinstance(tele.get("enabled"), bool)):
        out.append("telegram")
    if "stackVersion" in cfg and not stack_version_ok(cfg["stackVersion"]):
        out.append("stackVersion")
    if "assistants" in cfg:
        out += assistant_problems(cfg["assistants"])
    if any(IDLIKE.search(v) for v in strings(cfg)):
        out.append("id-shaped value")
    roles, tiers = cfg.get("roles"), cfg.get("tiers")
    if not isinstance(roles, dict) or not isinstance(tiers, dict):
        return out + ["roles/tiers"]
    out += [f"roles.{r}" for r in roles if r not in ROLES]
    out += [f"roles.{r} missing" for r in ROLES if r not in roles]
    for r, spec in roles.items():
        out += role_problems(r, spec, tiers)
    for t, spec in tiers.items():
        if not WORD.match(str(t)):
            out.append("tiers.?")
        if not isinstance(spec, dict):
            out.append(f"tiers.{t}")
            continue
        out += [f"tiers.{t}.{rt}" for rt in spec if rt not in RUNTIMES]
        out += [f"tiers.{t}.{rt} missing" for rt in RUNTIMES if rt not in spec]
        for rt, name in spec.items():
            if not isinstance(name, str) or not WORD.match(name) or IDLIKE.search(name):
                out.append(f"tiers.{t}.{rt}")
    return out


def report(bad):
    for b in dict.fromkeys(bad):
        line = re.sub(r"[\x00-\x1f\x7f\x85]", " ", f"ERR:config {b}")
        print("ERR:config redacted" if IDLIKE.search(line) else line[:80], file=sys.stderr)


def drift(cfg, path):
    """Lines for members that `members` and .claude/settings.json disagree on; none without both."""
    settings = os.path.join(os.path.dirname(path), "settings.json")
    if "members" not in cfg or not os.path.exists(settings):
        return []
    data = read_json(settings)
    enabled = data.get("enabledPlugins", {}) if isinstance(data, dict) else None
    if not isinstance(enabled, dict):
        return ["ERR:settings unreadable"]
    out = []
    for m in stack_members():
        if m.get("source") != REPO:
            continue
        name = m["name"]
        want = bool(m.get("required")) or name in [member_name(n) for n in cfg["members"]]
        on = enabled.get(f"{name}@{MARKET}") is True
        if want and not on:
            out.append(f"ERR:members {name} chosen, not enabled")
        elif on and not want:
            out.append(f"ERR:members {name} enabled, not chosen")
    return out


def check(args):
    cfg = load(args.path)
    if cfg is None:
        return 1
    bad = problems(cfg)
    report(bad)
    lines = [] if "members" in bad else drift(cfg, args.path)
    for line in lines:
        print(line, file=sys.stderr)
    if not bad and not lines:
        print("ok")
        line, err = behind(cfg)
        if err:
            return fail(err)
        if line:
            print(line)
    return 1 if bad or lines else 0


def apply_set(cfg, key, value):
    """Change one answer in cfg. Return (error line or None, whether a role changed). Never echoes key or value."""
    parts, on = key.split("."), {"on": True, "off": False}.get(value)
    if parts == ["repo"]:
        if not repo_ok(value):
            return "ERR:set value", False
        cfg["repo"] = value
        return None, False
    if parts == ["telegram"] or (len(parts) == 3 and parts[:2] == ["telegram", "kinds"] and parts[2] in KINDS):
        if on is None:
            return "ERR:set value", False
        tele = cfg["telegram"]
        if len(parts) == 1:
            tele["enabled"] = on
        elif isinstance(tele.get("kinds", {}), dict):
            tele.setdefault("kinds", {})[parts[2]] = on
        else:
            return "ERR:config telegram", False
    elif len(parts) == 2 and parts[0] == "members":
        parts[1] = member_name(parts[1])
        required = {m["name"] for m in stack_members() if m.get("required")}
        if parts[1] in required:
            return "ERR:set required member", False
        if parts[1] not in optional_members():
            return "ERR:set unknown key", False
        if on is None:
            return "ERR:set value", False
        names = cfg.get("members", [])
        if isinstance(names, list):
            names = [member_name(n) for n in names]
        cfg["members"] = names if on and parts[1] in names else [*names, parts[1]] if on else [n for n in names if n != parts[1]]
    elif len(parts) == 2 and parts[0] == "assistants":
        name = parts[1]
        if not assistant_name(name):
            return "ERR:set unknown key", False
        names = cfg.get("assistants", {})
        if value == "off":
            names = {k: v for k, v in names.items() if k != name}
        elif assistant_roles(value.split(",")):
            names = {**names, name: value.split(",")}
        else:
            return "ERR:set value", False
        if names:
            cfg["assistants"] = names
        else:
            cfg.pop("assistants", None)
    elif len(parts) == 3 and parts[0] == "roles" and parts[1] in ROLES and parts[2] in ("tier", "effort", "fallback"):
        spec, field = cfg["roles"][parts[1]], parts[2]
        if field == "fallback" and value == "none":
            spec.pop("fallback", None)
        elif not WORD.fullmatch(value) or IDLIKE.search(value) or value not in (EFFORTS if field == "effort" else cfg["tiers"]):
            return "ERR:set value", False
        else:
            spec[field] = value
        return None, True
    elif len(parts) == 2 and parts[0] == "reply" and parts[1] in ("max_words", "max_lines"):
        number = int(value) if re.fullmatch("[0-9]{1,6}", value) else 0
        if not reply_ok(parts[1], number):
            return "ERR:set value", False
        cfg.setdefault("reply", {})[parts[1]] = number
    else:
        return "ERR:set unknown key", False
    return None, False


def write_file(path, data):
    """Replace path (a symlink is followed) with data (bytes) through a private temp file beside it, keeping its mode."""
    path, tmp = os.path.realpath(path), None
    try:
        mode = os.stat(path).st_mode & 0o7777 if os.path.exists(path) else 0o644  # a new file: the usual mode
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".stack-")
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except OSError:
        if tmp:
            try:
                os.remove(tmp)
            except OSError:
                pass
        return False
    return True


def set_key(args):
    cfg = load(args.path)
    if cfg is None:
        return 1
    if problems(cfg):
        return fail("ERR:config invalid; run check")
    error, role = apply_set(cfg, args.key, args.value)
    if error:
        return fail(error)
    bad = problems(cfg)
    if bad:
        report(bad)
        return 1
    rule = args.rule or RULES[args.runtime]
    rule = rule if role and os.path.isfile(rule) else None
    try:
        with open(args.path, "rb") as f:
            before = f.read()
    except OSError:
        return fail("ERR:config not writable")
    board = board_repo_bytes(args.path, cfg["repo"]) if args.key == "repo" else None  # only the repo value changes
    if not write_file(args.path, (json.dumps(cfg, indent=2, ensure_ascii=False) + "\n").encode("utf-8")):
        return fail("ERR:config not writable")
    if board is not None and not write_file(board_path(args.path), board):
        if not write_file(args.path, before):  # else a failed set leaves both files as they were
            return fail("ERR:config not writable; config changed and not restored")
        return fail("ERR:config not writable")
    if rule and not write_file(rule, rule_text(cfg, args.runtime).encode("utf-8")):
        if not write_file(args.path, before):  # else a failed set leaves both files as they were
            return fail("ERR:rule not writable; config changed and not restored")
        return fail("ERR:rule not writable")
    print(f"set {args.key}")
    if rule:
        print(f"wrote {rule}")
    if args.key == "repo":
        print(apps_line(cfg, args.path))
    return 0


REQ_KEYS = ("plugin", "set", "skills", "source", "install", "for")


def read_json(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError, RecursionError):
        return None


def required(path):
    """Return (plugins, skills) from stack.json `requires`, or None when it is unusable."""
    data = read_json(path)
    items = data.get("requires") if isinstance(data, dict) else None
    plugins, skills = [], []
    if not isinstance(items, list):
        return None
    for item in items:
        if not isinstance(item, dict) or any(k not in REQ_KEYS for k in item):
            return None
        if "plugin" in item and ("set" in item or "skills" in item):
            return None
        if "plugin" in item and isinstance(item["plugin"], str) and WORD.fullmatch(item["plugin"]):
            plugins.append(item["plugin"])
        elif isinstance(item.get("set"), str) and WORD.fullmatch(item["set"]) and isinstance(item.get("skills"), list):
            names = item["skills"]
            if not names or not all(isinstance(n, str) and WORD.fullmatch(n) for n in names):
                return None
            skills += [(item["set"], n) for n in names]
        else:
            return None
    return plugins, skills


def has_plugin(name, roots, installed):
    if name in installed:
        return True
    for root in roots:
        data = read_json(os.path.join(root, "plugins", "installed_plugins.json"))
        listed = data.get("plugins") if isinstance(data, dict) else None
        if isinstance(listed, dict) and any(k.split("@")[0] == name for k in listed):
            return True
        if glob.glob(os.path.join(glob.escape(root), "plugins", "cache", "*", glob.escape(name), "*")):
            return True
        if glob.glob(os.path.join(glob.escape(root), "packages", glob.escape(name), "*")):
            return True
        for pattern in (glob.escape(name), glob.escape(name) + "~*"):
            if glob.glob(os.path.join(glob.escape(root), "plugins", "synced", "*", pattern)):
                return True
    return False


def has_skill(group, name, roots, installed):
    if name in installed or f"{group}:{name}" in installed:
        return True
    for root in roots:
        if os.path.isfile(os.path.join(root, "skills", name, "SKILL.md")):
            return True
        if glob.glob(os.path.join(glob.escape(root), "plugins", "cache", "*", glob.escape(group), "*", "skills", name, "SKILL.md")):
            return True
        if glob.glob(os.path.join(glob.escape(root), "packages", glob.escape(group), "*", "skills", name, "SKILL.md")):
            return True
        for pattern in (glob.escape(group), glob.escape(group) + "~*"):
            if glob.glob(os.path.join(glob.escape(root), "plugins", "synced", "*", pattern, "skills", name, "SKILL.md")):
                return True
    return False


def requires(args):
    got = required(args.stack)
    if got is None:
        return fail("ERR:requires unreadable")
    plugins, skills = got
    home, here = os.path.expanduser("~"), os.getcwd()
    deps = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share"), "ai-deps", ".state")
    if args.installed is None:
        roots = [os.path.join(b, d) for b in (home, here) for d in (".claude", ".codex", ".agents")] + [os.path.join(deps, r) for r in RUNTIMES]
    else:  # the report given with the names stands in for the Claude Code folders
        roots = [os.path.join(b, d) for b in (home, here) for d in (".codex", ".agents")]
    roots += args.root or []
    installed = set(args.installed or ())
    gone = [p for p in plugins if not has_plugin(p, roots, installed)]
    gone += [f"{g}:{n}" for g, n in skills if g not in gone and not has_skill(g, n, roots, installed)]
    if gone:
        return fail("ERR:requires missing " + ", ".join(gone))
    print("ok")
    return 0


DB_POLICY = ("Claude never connects to or queries a project database (no SQL or database connector tool, no database client, "
             "no connection string). A database read or write is a checked-in script that runs in CI/CD or a job, and Claude reads "
             "that run's output. Tests on an in-memory or embedded database are not database access.")
DB_DENY = ("mcp__Neon", "mcp__claude_ai_Neon", "Bash(psql *)", "Bash(pg_dump *)", "Bash(pg_restore *)", "Bash(pgcli *)",
           "Bash(mysql *)", "Bash(neonctl *)", "Bash(fly postgres *)", "Bash(flyctl postgres *)")
# The owner allows a merge after review: only at a pinned sha, by merge commit, or through the board's merge script.
MERGE_ALLOW = ("Bash(gh api -X PUT repos/*/pulls/*/merge -f merge_method=merge -f sha=*)",
               "Bash(bash */dispatcher-board/scripts/merge-at-sha.sh *)")


def rule_text(cfg, runtime):
    lines = [f"# Stack models ({'Codex' if runtime == 'codex' else 'Claude Code'})\n",
             "Skills name roles only. This rule wins over outside skill sets' defaults, e.g. pstack's.\n"]
    for role in sorted(cfg["roles"]):
        spec = cfg["roles"][role]
        line = f"{role}: {cfg['tiers'][spec['tier']][runtime]}, effort {spec['effort']}."
        if "fallback" in spec:
            line += f" After the same step fails twice: {cfg['tiers'][spec['fallback']][runtime]}, same effort."
        lines.append(line)
    lines.append("\nA doubt goes to consult, never to the owner; follow its answer.")
    lines.append(f"\n{DB_POLICY}")
    cli, verb = ("codex", "add") if runtime == "codex" else ("claude", "install")
    lines.append(f"\nIf a stack member is not loaded, reply in one line naming it and its fix, and never ask the owner for skill files: `{cli} plugin marketplace add Shaked/ai`, then `{cli} plugin {verb} <member>@shaked-plugins`; another member: ask the owner for its marketplace.")
    return "".join(line + "\n" for line in lines)


def render(args):
    cfg = load(args.path)
    if cfg is None:
        return 1
    if problems(cfg):
        return fail("ERR:config invalid; run check")
    print(rule_text(cfg, args.runtime), end="")
    return 0


def has_hook(starts, command):
    return any(isinstance(group, dict) and isinstance(group.get("hooks"), list)
               and any(isinstance(h, dict) and h.get("command") == command for h in group["hooks"]) for group in starts)


def session(args):
    """Stack in .claude/settings.json with a SessionStart fallback (Claude Code); worktrees ignored (both). Quiet when unchanged."""
    if not os.path.isdir(args.root):
        print("ERR:root not a directory", file=sys.stderr)
        return 1
    path = os.path.join(args.root, ".claude", "settings.json")
    if args.runtime == "claude":
        data = {}
        try:
            if os.path.exists(path):
                with open(path, encoding="utf-8-sig") as f:
                    data = json.load(f)
            if not isinstance(data, dict) or not all(isinstance(data.get(k, {}), dict) for k in ("extraKnownMarketplaces", "enabledPlugins", "hooks", "permissions")):
                raise ValueError
            deny = data.get("permissions", {}).get("deny", [])
            allow = data.get("permissions", {}).get("allow", [])
            if not isinstance(deny, list) or not isinstance(allow, list):
                raise ValueError
            starts = data.get("hooks", {}).get("SessionStart", [])
            if not isinstance(starts, list):
                raise ValueError
        except (OSError, ValueError, RecursionError):
            print("ERR:settings unreadable; not changed", file=sys.stderr)
            return 1
        with open(STACK_JSON, encoding="utf-8") as f:
            required = [m["name"] for m in json.load(f)["members"] if m.get("required") and m.get("source") == REPO]
        if not has_hook(starts, HOOK_COMMAND):
            starts = [*starts, HOOK]
        pinned = data.get("extraKnownMarketplaces", {}).get(MARKET)
        pinned = pinned.get("source") if isinstance(pinned, dict) else None
        ref = pinned.get("ref") if isinstance(pinned, dict) else None
        source = {"source": "github", "repo": REPO, **({"ref": ref} if ref else {})}
        markets = {**data.get("extraKnownMarketplaces", {}), MARKET: {"source": source}}
        perms = {**data.get("permissions", {}), "allow": [*allow, *(a for a in MERGE_ALLOW if a not in allow)],
                 "deny": [*deny, *(d for d in DB_DENY if d not in deny)]}
        cfg = load(os.path.join(args.root, ".claude", "stack.json"), quiet=True)
        chosen = cfg.get("members") if cfg else None
        picked = [n for n in map(member_name, chosen) if n in optional_members() and n != "permissions"] if isinstance(chosen, list) else []
        plugins = {**{f"{n}@{MARKET}": True for n in ["shaked-stack", *required, *picked]}, **data.get("enabledPlugins", {})}
        new = {**data, "extraKnownMarketplaces": markets, "enabledPlugins": plugins, "permissions": perms,
               "hooks": {**data.get("hooks", {}), "SessionStart": starts}}
        if new != data:
            tmp = path + ".tmp"
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write(json.dumps(new, indent=2, ensure_ascii=False) + "\n")
                os.replace(tmp, path)
            except OSError:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                print("ERR:settings not writable; not changed", file=sys.stderr)
                return 1
            print("wrote .claude/settings.json")
        script = os.path.join(args.root, "scripts", "cloud-plugins.sh")
        if not os.path.lexists(script):
            try:
                os.makedirs(os.path.dirname(script), exist_ok=True)
                shutil.copyfile(TEMPLATE, script)
            except OSError:
                print("ERR:script not writable; not changed", file=sys.stderr)
                return 1
            print("wrote scripts/cloud-plugins.sh")
    gitignore = os.path.join(args.root, ".gitignore")
    try:
        text = open(gitignore, encoding="utf-8").read() if os.path.exists(gitignore) else ""
        if not {IGNORE, "/" + IGNORE, IGNORE.rstrip("/"), "/" + IGNORE.rstrip("/")} & {line.strip() for line in text.splitlines()}:
            with open(gitignore, "a", encoding="utf-8") as f:
                f.write(("" if not text or text.endswith("\n") else "\n") + IGNORE + "\n")
            print(f"added {IGNORE} to .gitignore")
    except (OSError, ValueError):
        print("ERR:gitignore unreadable or not writable; not changed", file=sys.stderr)
        return 1
    return 0


def start_dispatcher(args):
    """Print the paste-ready prompt and the tools to pre-approve for that session. Creates and writes nothing."""
    cfg = load(args.path)
    if cfg is None:
        return 1
    if problems(cfg):
        return fail("ERR:config invalid; run check")
    board = read_json(args.board_config)
    number = board.get("board") if isinstance(board, dict) else None
    if type(number) is not int or number < 1:
        return fail("ERR:start no board")
    repo = cfg["repo"]
    if board.get("repo") != repo or not REPO_NAME.match(repo):
        return fail("ERR:start repo")
    folder = args.board_skill_dir or ""
    if not SKILL_DIR.match(folder) or not all(os.path.isfile(os.path.join(folder, "scripts", n)) for n in BOARD_SCRIPTS):
        return fail("ERR:start skill dir")
    try:
        with open(START, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return fail("ERR:start template unreadable")
    paragraphs = text.split("\n\n")  # prompt, tool lines, polling line; the last one only when a poll holder exists
    text = (paragraphs[0] if args.runtime == "codex" else "\n\n".join(paragraphs[:2])) + "\n"
    holder = next((name for name, roles in cfg.get("assistants", {}).items() if "poll" in roles), None)
    if holder:
        text += "\n" + paragraphs[2].replace("<assistant>", holder)
    text = text.replace("<repo>", repo).replace("<board>", str(number)).replace("<dir>", folder.rstrip("/"))
    if IDLIKE.search(text):
        return fail("ERR:start redacted")
    print(text, end="")
    return 0


def assistant_command(role, repo, board):
    """The command a role's SKILL.md runs; its script sits beside the SKILL.md, in scripts/."""
    run = "python3 -I scripts/assistant-read.py"
    if role == "poll":
        return f"{run} poll --repo {repo} --board {board} --minutes 35"
    if role == "status":
        return f"{run} status --repo {repo} --board {board}"
    if role == "notify":
        return f"{run} notify --repo {repo} --label owner --hours 24"
    return f"{run} audit --repo {repo} --hours 168"


def export_lint(text):
    """True when the template prose names a runtime feature, a model tier or a secret shape. Values from the config are not linted here."""
    low = text.lower()
    return any(word in low for word in EXPORT_WORDS) or bool(TIER_NAMES.search(text)) or bool(IDLIKE.search(text))


def export(args):
    """Render each role of one assistant as stack-<role>/SKILL.md with a copy of assistant-read.py; lint all, then write."""
    cfg = load(args.path)
    if cfg is None:
        return 1
    if problems(cfg):
        return fail("ERR:config invalid; run check")
    roles = cfg.get("assistants", {}).get(args.assistant)
    if not isinstance(roles, list):
        return fail("ERR:export assistant")
    board = None
    if {"poll", "status"} & set(roles):
        data = read_json(args.board_config)
        number = data.get("board") if isinstance(data, dict) else None
        if type(number) is not int or number < 1 or data.get("repo") != cfg["repo"]:
            return fail("ERR:export board")
        board = number
    out = os.path.abspath(args.out)
    if os.path.lexists(out) and (not os.path.isdir(out) or os.listdir(out)):
        return fail("ERR:export out not empty")
    try:
        with open(ASSISTANT_TEMPLATE, encoding="utf-8") as f:
            template = f.read()
        with open(ASSISTANT_READ, "rb") as f:
            script = f.read()
    except OSError:
        return fail("ERR:export template unreadable")
    repo = cfg["repo"]  # it goes into a shell command the assistant runs: a plain owner/name, no dot parts
    if not REPO_NAME.fullmatch(repo) or {".", ".."} & set(repo.split("/")):
        return fail("ERR:export repo")
    prose = template
    for slot in PLACEHOLDERS:
        prose = prose.replace(slot, "")
    texts = {}
    for role in roles:
        folder = f"stack-{role}"
        texts[f"{folder}/SKILL.md"] = (template.replace("<folder>", folder).replace("<role>", role)
                                       .replace("<assistant>", args.assistant)
                                       .replace("<command>", assistant_command(role, repo, board)))
    names = [*texts, *(f"stack-{role}/scripts/assistant-read.py" for role in roles)]
    if export_lint(prose) or not all(EXPORT_FILES.fullmatch(name) for name in names):
        return fail("ERR:export lint")
    if any(IDLIKE.search(text) or any(slot in text for slot in PLACEHOLDERS) for text in texts.values()):
        return fail("ERR:export lint")
    files = {name: text.encode("utf-8") for name, text in texts.items()}
    files.update({f"stack-{role}/scripts/assistant-read.py": script for role in roles})
    if args.zip:
        for role in roles:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
                for name in sorted(n for n in files if n.startswith(f"stack-{role}/")):
                    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))  # fixed time: the same bytes every run
                    info.external_attr = 0o644 << 16
                    info.compress_type = zipfile.ZIP_DEFLATED
                    archive.writestr(info, files[name])
            files[f"stack-{role}.zip"] = buf.getvalue()
    try:
        os.makedirs(out, exist_ok=True)
        for name in sorted(files):
            path = os.path.join(out, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if not write_file(path, files[name]):
                return fail("ERR:export not writable")
            print(f"wrote {name}")
    except OSError:
        return fail("ERR:export not writable")
    return 0


SEMVER = re.compile(r"^(\d{1,4})\.(\d{1,4})\.(\d{1,4})$")
DELETE_PATH = re.compile(r"^[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*$")
CHANGELOG, CHANGELOG_KEYS, NOTHING = "changelog.json", ("version", "summary", "hosts", "delete"), "nothing to do"
HERE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))  # this plugin's folder


def stack_version_ok(value):
    return isinstance(value, dict) and all(
        isinstance(k, str) and WORD.match(k) and isinstance(v, str) and SEMVER.match(v) for k, v in value.items())


def semver(text):
    return tuple(int(part) for part in SEMVER.match(text).groups())


def safe_path(path):
    """A path under the host folder: plain names only, no empty, dot or dot-dot part."""
    return bool(DELETE_PATH.match(path)) and all(part not in (".", "..") for part in path.split("/"))


def plugin_base(name):
    """Folder of a stack member's plugin: its checkout beside this plugin, else its newest cache version."""
    if name == "shaked-stack":
        return HERE
    beside = os.path.join(os.path.dirname(HERE), name)
    if os.path.isdir(beside):
        return beside
    cache = os.path.dirname(os.path.dirname(HERE))
    found = [d for d in glob.glob(os.path.join(glob.escape(cache), glob.escape(name), "*")) if os.path.isdir(d)]
    return max(found, key=lambda d: version_key(os.path.basename(d)), default=None)


def member_versions():
    """Version per stack member from its manifest. A member with no readable manifest is left out."""
    names = ["shaked-stack", *(m["name"] for m in stack_members() if m.get("source") == REPO)]
    out = {}
    for name in names:
        base = plugin_base(name)
        data = read_json(os.path.join(base, ".claude-plugin", "plugin.json")) if base else None
        version = data.get("version") if isinstance(data, dict) else None
        if isinstance(version, str) and SEMVER.match(version):
            out[name] = version
    return out


def changelog(name):
    """A member's changelog.json as (version, hosts, delete) rows, oldest first; None when missing or not valid."""
    base = plugin_base(name)
    data = read_json(os.path.join(base, CHANGELOG)) if base else None
    rows = data.get("versions") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return None
    out = []
    for row in rows:
        if not isinstance(row, dict) or any(k not in CHANGELOG_KEYS for k in row) or not isinstance(row.get("summary", ""), str):
            return None
        version, hosts, delete = row.get("version"), row.get("hosts"), row.get("delete", [])
        if not isinstance(version, str) or not SEMVER.match(version) or not isinstance(hosts, str) or not hosts.strip():
            return None
        if not isinstance(delete, list) or not all(isinstance(p, str) and safe_path(p) for p in delete):
            return None
        if out and semver(version) <= semver(out[-1][0]):
            return None
        out.append((version, hosts.strip(), delete))
    return out


def recorded(cfg):
    """stackVersion as the config records it; anything that is not a version is ignored."""
    raw = cfg.get("stackVersion")
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in raw.items() if isinstance(k, str) and isinstance(v, str) and SEMVER.match(v)}


def steps(cfg):
    """Changelog rows after the version each member recorded, up to its current one: (name, version, hosts, delete).
    Returns (rows, None), or (None, error line)."""
    have, now, rows = recorded(cfg), member_versions(), []
    for name, current in now.items():
        entries = changelog(name)
        if entries is None:
            return None, f"ERR:changelog {name}"
        if name in have:
            floor = semver(have[name])
        else:  # never recorded: the host has the version where the changelog starts
            floor = semver(entries[0][0]) if entries else semver(current)
        rows += [(name, v, hosts, delete) for v, hosts, delete in entries if floor < semver(v) <= semver(current)]
    return rows, None


def behind(cfg):
    """(one line when the host is behind, error line or None)."""
    rows, err = steps(cfg)
    if err or not rows:
        return None, err
    waiting = sum(1 for row in rows if row[2] != NOTHING)
    count = f"behind {len(rows)} version{'' if len(rows) == 1 else 's'}, "
    return count + (f"{waiting} step{'' if waiting == 1 else 's'} waiting" if waiting else "none waiting"), None


def migrate(cfg):
    """Scripted, idempotent: an old string role becomes {tier, effort, fallback} from its defaults. Returns the roles changed."""
    roles, tiers = cfg.get("roles"), cfg.get("tiers")
    if not isinstance(roles, dict) or not isinstance(tiers, dict):
        return []
    done = []
    for role, spec in roles.items():
        if role in ROLES and isinstance(spec, str):
            tier = spec if spec in tiers else ROLES[role]["tier"]
            roles[role] = {**ROLES[role], "tier": tier}
            done.append(role)
    return done


def plain(text):
    return re.sub(r"[\x00-\x1f\x7f\x85]", " ", text)


def read_bytes_or_none(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def update(args):
    """Migrate the config, re-render session and the model rule, then record stackVersion. Dry run changes nothing."""
    cfg = load(args.path)
    if cfg is None:
        return 1
    before = read_bytes_or_none(args.path)
    if before is None:
        return fail(READ_ERR)
    migrated = migrate(cfg)
    bad = problems({k: v for k, v in cfg.items() if k != "stackVersion"})  # the recorded versions are replaced below
    if bad:
        report(bad)
        return 1
    rows, err = steps(cfg)
    if err:
        return fail(err)
    now = member_versions()
    if "shaked-stack" not in now:
        return fail("ERR:versions unreadable")
    cfg["stackVersion"] = now
    config = (json.dumps(cfg, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    root = os.path.dirname(os.path.dirname(os.path.abspath(args.path)))
    rule_path, rule = os.path.join(root, RULES[args.runtime]), rule_text(cfg, args.runtime).encode("utf-8")
    old_rule = read_bytes_or_none(rule_path)
    lines = [f"migrated roles.{role}" for role in migrated]
    for name, version, hosts, _ in rows:
        lines += [f"{name} {version}", f"Hosts: {plain(hosts)}"]
    lines += [f"Hosts: delete {p}" for _, _, _, delete in rows for p in delete if os.path.lexists(os.path.join(root, p))]
    lines += [plain(f"Hosts: on the owner's yes remove {l.split()[1]}@{MARKET} from .claude/settings.json")
              for l in drift(cfg, args.path) if l.endswith("enabled, not chosen")]  # an owner step, printed as data; never removed here
    changed = bool(lines or config != before or rule != old_rule)
    if args.dry_run:
        pending = (["would write stack config"] if config != before else []) + (["would write model rule"] if rule != old_rule else [])
        print("dry run: nothing written")
        print("\n".join(pending + lines) if changed else "nothing to change")
        return 0
    if session(argparse.Namespace(root=root, runtime=args.runtime)) != 0:
        return 1
    if rule != old_rule:
        try:
            os.makedirs(os.path.dirname(rule_path), exist_ok=True)
        except OSError:
            return fail("ERR:rule not writable")
        if not write_file(rule_path, rule):
            return fail("ERR:rule not writable")
        print("wrote model rule")
    if config != before and not write_file(args.path, config):  # the config goes last: a failed run is run again
        return fail("ERR:config not writable")
    if config != before:
        print("wrote stack config")
    print("\n".join(lines) if lines else "up to date" if not changed else "updated")
    return 0


def word_count(data):
    return sum(1 for token in data.split() if re.search(rb"[\x21-\x7e]", token))


def grams(text):
    words = re.findall(r"\w+", text.lower())
    return {tuple(words[i:i + 5]) for i in range(len(words) - 4)}


def blocks(text):
    """(first line number, start, end) of each blank-line block; a fenced block is never split."""
    out, start, first, fence, pos = [], None, 0, False, 0
    for number, line in enumerate(text.splitlines(keepends=True), 1):
        if line.lstrip().startswith("```"):
            fence = not fence
        if line.strip() or fence:
            if start is None:
                start, first = pos, number
        elif start is not None:
            out.append((first, start, pos))
            start = None
        pos += len(line)
    if start is not None:
        out.append((first, start, len(text)))
    return out


VERSION = re.compile(r"^v?(\d+(?:\.\d+)*)(?:-([0-9A-Za-z.-]+))?$")


def version_key(folder):
    """Sort key for a cache version folder: 1.10.0 is newer than 1.9.0, a pre-release ranks below its release,
    and names that are not versions (commit shas, say) sort after every numeric version, by name."""
    m = VERSION.match(folder)
    if not m:
        return (1, [], 0, "", folder)
    pre = m.group(2)
    return (0, [int(p) for p in m.group(1).split(".")], 0 if pre else 1, pre or "", folder)


def corpus(host, rules):
    """Words of the stack members' skills (checkout or cache layout beside this plugin) and the model rule files."""
    here = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
    top, files = os.path.dirname(here), list(rules or ())
    files += [os.path.join(host, r) for r in RULES.values()]
    for name in ("shaked-stack", *(m["name"] for m in stack_members() if m.get("source") == REPO)):
        # checkout: <plugins>/<name>/skills; cache: <market>/<name>/<version>/skills, the newest version only
        versions = [d for d in glob.glob(os.path.join(glob.escape(os.path.dirname(top)), glob.escape(name), "*")) if os.path.isdir(d)]
        for base in [os.path.join(top, name), *sorted(versions, key=lambda d: version_key(os.path.basename(d)))[-1:]]:
            files += glob.glob(os.path.join(glob.escape(base), "skills", "**", "*.md"), recursive=True)
    out = set()
    for name in files:
        try:
            with open(name, encoding="utf-8") as f:
                out |= grams(f.read())
        except (OSError, ValueError):
            pass
    return out


def virtual(path):
    """True when the path resolves under /proc or /sys."""
    real = os.path.realpath(path)
    return any(real == v or real.startswith(v + os.sep) for v in VIRTUAL)


def fd_virtual(fd):
    """Linux: the file the descriptor really holds, from /proc/self/fd, is under /proc or /sys. Skipped where the link is absent."""
    link = f"/proc/self/fd/{fd}"
    return os.path.islink(link) and virtual(os.readlink(link))


def read_regular(path):
    """Bytes of a regular file. The stat before the open refuses a FIFO, tty or device without opening it; O_NONBLOCK
    keeps a FIFO swapped in at the last moment from blocking; fstat and the descriptor's own link judge the open file."""
    if virtual(path) or not stat.S_ISREG(os.stat(path).st_mode):
        raise OSError
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode) or virtual(path) or fd_virtual(fd):  # a directory, FIFO, device or /proc file is never read
            raise OSError
        chunks = []
        while chunk := os.read(fd, 1 << 16):
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def agents_md(args):
    """Report AGENTS.md paragraphs that repeat the stack's text; --trim prints the file without them. Never writes."""
    try:
        raw = read_regular(args.path)
        text = raw.decode("utf-8-sig")
    except (OSError, ValueError):
        return fail("ERR:agents-md unreadable")
    known, found = corpus(os.path.dirname(os.path.abspath(args.path)), args.rules), []
    for line, start, end in blocks(text):
        block = text[start:end]
        have = grams(block)
        same = len(have & known)
        if len(block.split()) >= 8 and FIRST_LINE not in block and have and 100 * same >= 60 * len(have):
            found.append((line, start, end, 100 * same // len(have)))
    if not args.trim:
        print(f"words {word_count(raw)}")
        for line, _, _, share in found:
            print(f"repeats line {line} ({share}%)")
        return 0
    out, last = "", 0
    for _, start, end, _ in found:
        out += text[last:start]
        last = end
        last = BLANKS.match(text, last).end()  # the blank lines after it go too
        if last >= len(text):  # a removed tail: keep one newline after what stays
            out = out.rstrip() + "\n" if out.strip() else ""
    out += text[last:]
    if IDLIKE.search(out):
        return fail("ERR:agents-md redacted")
    print(out, end="")
    return 0


def quiet_usage(message):
    print("ERR:usage; see --help", file=sys.stderr)  # argparse would echo the bad word
    sys.exit(2)


def parse_set(words):
    """`set` by hand, so a value that starts with a dash is a value on every Python. None: usage error."""
    opts, rest, it = {"--path": ".claude/stack.json", "--runtime": "claude", "--rule": None}, [], iter(words)
    for word in it:
        name, eq, value = word.partition("=")
        if word == "--":
            continue
        if name in opts:
            value = value if eq else next(it, None)
            if value is None:
                return None
            opts[name] = value
        else:
            rest.append(word)
    if len(rest) != 2 or opts["--runtime"] not in RUNTIMES:
        return None
    return argparse.Namespace(key=rest[0], value=rest[1], path=opts["--path"], runtime=opts["--runtime"], rule=opts["--rule"])


def main(argv=None):
    words = sys.argv[1:] if argv is None else list(argv)
    if words[:1] == ["set"] and "-h" not in words and "--help" not in words:
        args = parse_set(words[1:])
        if args is None:
            print("ERR:usage; see --help", file=sys.stderr)  # never the words: argparse would echo them
            return 2
        return set_key(args)
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("session")
    s.add_argument("--root", default=".", help="host repository")
    s.add_argument("--runtime", choices=RUNTIMES, default="claude")
    s.set_defaults(fn=session)
    s = sub.add_parser("set")
    s.add_argument("key")
    s.add_argument("value")
    s.add_argument("--path", default=".claude/stack.json")
    s.add_argument("--runtime", choices=RUNTIMES, default="claude")
    s.add_argument("--rule", help="model rule to rewrite after a role change; default per runtime")
    s.error = quiet_usage
    s.set_defaults(fn=set_key)
    for name, fn in (("start-dispatcher", start_dispatcher), ("agents-md", agents_md)):
        s = sub.add_parser(name)
        s.add_argument("--path", default=".claude/stack.json" if name == "start-dispatcher" else "AGENTS.md")
        if name == "start-dispatcher":
            s.add_argument("--board-skill-dir", help="absolute folder of the dispatcher-board skill")
            s.add_argument("--board-config", default=".claude/dispatcher-board.json")
            s.add_argument("--runtime", choices=RUNTIMES, default="claude")
        else:
            s.add_argument("--rules", action="append", help="another file whose text the stack repeats; may be given again")
            s.add_argument("--trim", action="store_true", help="print the file without the repeated paragraphs; never writes")
        s.set_defaults(fn=fn)
    s = sub.add_parser("export")
    s.add_argument("--assistant", required=True, help="a name under assistants in the config")
    s.add_argument("--out", required=True, help="an empty folder to write into")
    s.add_argument("--zip", action="store_true", help="also write stack-<role>.zip per role")
    s.add_argument("--path", default=".claude/stack.json")
    s.add_argument("--board-config", default=".claude/dispatcher-board.json")
    s.set_defaults(fn=export)
    s = sub.add_parser("update")
    s.add_argument("--path", default=".claude/stack.json")
    s.add_argument("--runtime", choices=RUNTIMES, default="claude")
    s.add_argument("--dry-run", action="store_true", help="print the steps; change nothing")
    s.set_defaults(fn=update)
    for name, fn in (("init", init), ("check", check), ("requires", requires), ("render-rule", render)):
        s = sub.add_parser(name)
        s.set_defaults(fn=fn)
        if name == "requires":
            s.add_argument("--stack", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../stack.json"))
            s.add_argument("--root", action="append", help="another folder to look in, added to the user and project .claude, .codex, .agents and the ai-deps .state folders")
            s.add_argument("--installed", nargs="*", help="names the runtime or the owner reported, as name or set:name; with it only the .codex and .agents folders are scanned")
            continue
        s.add_argument("--path", default=".claude/stack.json")
        if name == "init":
            s.add_argument("--repo", default="")
            s.add_argument("--owner-login", default="")
            s.add_argument("--owner-name", default="")
            s.add_argument("--footer", default="")
            s.add_argument("--telegram", action="store_true", help="owner asked for Telegram")
        if name == "render-rule":
            s.add_argument("--runtime", choices=("claude", "codex"), default="claude")
    if any(w in QUIET for w in words):
        for q in (p, *sub.choices.values()):
            q.error = quiet_usage
    args = p.parse_args(words)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
