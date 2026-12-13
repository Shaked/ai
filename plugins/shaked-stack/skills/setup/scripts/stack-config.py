"""Stack config: init | check | requires | render-rule. Stdlib only, no network. Run with python3 -I."""

import argparse
import glob
import json
import os
import re
import shutil
import sys

KEYS = ("repo", "ownerLogin", "ownerName", "footer", "roles", "tiers", "telegram")
OPTIONAL = ("reply",)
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
READ_ERR = "ERR:config unreadable"
STACK_JSON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "stack.json")
REPO, MARKET, IGNORE = "Shaked/ai", "shaked-plugins", ".claude/worktrees/"
TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "templates", "cloud-plugins.sh")
HOOK_COMMAND = 'bash "$CLAUDE_PROJECT_DIR/scripts/cloud-plugins.sh"'
HOOK = {"matcher": "startup|resume", "hooks": [{"type": "command", "command": HOOK_COMMAND, "timeout": 180}]}


def defaults(args):
    return {
        "repo": args.repo, "ownerLogin": args.owner_login, "ownerName": args.owner_name,
        "footer": args.footer, "roles": {r: dict(v) for r, v in ROLES.items()},
        "tiers": {k: dict(v) for k, v in TIERS.items()}, "telegram": {"enabled": bool(args.telegram)},
    }


def fail(message):
    print(message, file=sys.stderr)
    return 1


def init(args):
    if os.path.exists(args.path):
        have = load(args.path, quiet=True)
        missing = [k for k in KEYS if not isinstance(have, dict) or k not in have]
        return fail(f"ERR:exists {args.path}; not overwritten; missing keys: {', '.join(missing) or 'none'}")
    try:
        data = (json.dumps(defaults(args), indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        os.makedirs(os.path.dirname(os.path.abspath(args.path)), exist_ok=True)
        with open(args.path, "xb") as f:
            f.write(data)
    except (OSError, ValueError):
        return fail("ERR:config not writable")
    print(f"wrote {args.path}")
    return 0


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


def problems(cfg):
    if not isinstance(cfg, dict):
        return ["config"]
    out = ["unknown key" for k in cfg if k not in KEYS + OPTIONAL] + ["allow key" for _ in allow_keys(cfg)]
    out += [k for k in KEYS if k not in cfg]
    out += [f"{k} type" for k in TEXT_KEYS if k in cfg and not isinstance(cfg[k], str)]
    reply = cfg.get("reply", {})
    if not isinstance(reply, dict) or not all(reply_ok(k, v) for k, v in reply.items()):
        out.append("reply")
    tele = cfg.get("telegram")
    if "telegram" in cfg and (not isinstance(tele, dict) or not isinstance(tele.get("enabled"), bool)):
        out.append("telegram")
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


def check(args):
    cfg = load(args.path)
    if cfg is None:
        return 1
    bad = problems(cfg)
    for b in dict.fromkeys(bad):
        line = re.sub(r"[\x00-\x1f\x7f\x85]", " ", f"ERR:config {b}")
        print("ERR:config redacted" if IDLIKE.search(line) else line[:80], file=sys.stderr)
    if not bad:
        print("ok")
    return 1 if bad else 0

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
    roots = [os.path.join(b, d) for b in (home, here) for d in (".claude", ".codex", ".agents")] + [os.path.join(deps, r) for r in RUNTIMES] + (args.root or [])
    installed = set(args.installed or ())
    gone = [p for p in plugins if not has_plugin(p, roots, installed)]
    gone += [f"{g}:{n}" for g, n in skills if g not in gone and not has_skill(g, n, roots, installed)]
    if gone:
        return fail("ERR:requires missing " + ", ".join(gone))
    print("ok")
    return 0


def render(args):
    cfg = load(args.path)
    if cfg is None:
        return 1
    if problems(cfg):
        return fail("ERR:config invalid; run check")
    runtime = "Codex" if args.runtime == "codex" else "Claude Code"
    print(f"# Stack models ({runtime})\n")
    print("Skills name roles only. This rule wins over outside skill sets' defaults, e.g. pstack's.\n")
    for role in sorted(cfg["roles"]):
        spec = cfg["roles"][role]
        line = f"{role}: {cfg['tiers'][spec['tier']][args.runtime]}, effort {spec['effort']}."
        if "fallback" in spec:
            line += f" After the same step fails twice: {cfg['tiers'][spec['fallback']][args.runtime]}, same effort."
        print(line)
    print("\nA doubt goes to consult, never to the owner; follow its answer.")
    cli, verb = ("codex", "add") if args.runtime == "codex" else ("claude", "install")
    print(f"\nIf a stack member is not loaded, reply in one line naming it and its fix, and never ask the owner for skill files: `{cli} plugin marketplace add Shaked/ai`, then `{cli} plugin {verb} <member>@shaked-plugins`; another member: ask the owner for its marketplace.")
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
            if not isinstance(data, dict) or not all(isinstance(data.get(k, {}), dict) for k in ("extraKnownMarketplaces", "enabledPlugins", "hooks")):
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
        markets = {**data.get("extraKnownMarketplaces", {}), MARKET: {"source": {"source": "github", "repo": REPO}}}
        plugins = {**{f"{n}@{MARKET}": True for n in ["shaked-stack", *required]}, **data.get("enabledPlugins", {})}
        new = {**data, "extraKnownMarketplaces": markets, "enabledPlugins": plugins,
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


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("session")
    s.add_argument("--root", default=".", help="host repository")
    s.add_argument("--runtime", choices=RUNTIMES, default="claude")
    s.set_defaults(fn=session)
    for name, fn in (("init", init), ("check", check), ("requires", requires), ("render-rule", render)):
        s = sub.add_parser(name)
        s.set_defaults(fn=fn)
        if name == "requires":
            s.add_argument("--stack", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../stack.json"))
            s.add_argument("--root", action="append", help="another folder to look in, added to the user and project .claude, .codex, .agents and the ai-deps .state folders")
            s.add_argument("--installed", nargs="*", help="names the runtime or the owner reported, as name or set:name")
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
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
