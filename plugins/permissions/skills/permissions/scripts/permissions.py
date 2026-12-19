"""Read-only allow policy for a PreToolUse hook. It allows or says nothing; it never denies.

Any doubt returns False and the normal prompt runs. No network, no secrets, no regular expressions over command text.
"""

import json
import os
import sys

CONFIG = ".claude/permissions.json"
BASH_KEYS = {"command", "description", "timeout", "run_in_background"}
SENSITIVE = (".env", ".ssh", ".aws", ".gnupg", ".netrc", ".npmrc", ".pypirc", "credential", "secret", "token",
             "id_rsa", "id_ed25519", ".pem", ".key", "/etc/", "/proc/", ".git/config")
GIT_READ = {"status", "log", "diff", "show", "blame", "rev-parse", "ls-files", "ls-tree", "rev-list", "describe",
            "shortlog", "merge-base", "grep", "diff-tree"}
# configured helpers run unless these flags are present (diff.external, textconv drivers)
# and they must come first, so they cannot sit after -- or be taken as another option's value
GIT_NEEDS = {"diff": ("--no-ext-diff", "--no-textconv"), "show": ("--no-textconv", "--no-show-signature"),
             "blame": ("--no-textconv",), "log": ("--no-textconv", "--no-show-signature")}
GIT_SUB = {"grep": ("--untracked", "--no-index"), "diff": ("--no-index",)}
GIT_OPTS = ("--output", "--ext-diff", "--textconv", "--open-files-in-pager", "--exec-path", "--upload-pack",
            "--show-signature")
FIND_BAD = {"-exec", "-execdir", "-ok", "-okdir", "-delete", "-fprint", "-fprint0", "-fprintf", "-fls", "-files0-from"}
GH_FLAGS = {"--paginate", "--slurp", "-i", "--include"}
# command -> (short option letters, long option names) that must not appear
FILES = {"ls": ("", ()), "cat": ("", ()), "head": ("", ()), "tail": ("fF", ("--follow",)), "wc": ("", ("--files0-from",)),
         "stat": ("", ()), "pwd": ("", ()), "du": ("", ("--files0-from",)), "basename": ("", ()),
         "dirname": ("", ()), "realpath": ("", ()), "grep": ("rRd", ("--recursive", "--dereference-recursive", "--directories")),
         "find": ("", ())}
CODEX = (("git", "status"), ("git", "rev-parse"), ("git", "ls-files"), ("ls",), ("pwd",))


# ---- shell ----

def split_shell(text):
    """Words of one simple command, or None when the text holds anything but quoted or plain words."""
    text, words, cur, have, i = text.strip(), [], [], False, 0
    while i < len(text):
        c = text[i]
        if c in "'\"":
            j = text.find(c, i + 1)
            if j < 0 or (c == '"' and any(x in text[i + 1:j] for x in "$`\\!")):
                return None
            cur.append(text[i + 1:j])
            have, i = True, j + 1
        elif c in " \t":
            if have:
                words.append("".join(cur))
                cur, have = [], False
            i += 1
        elif c in ";&|<>()$`\\{}!#*?[]\n\r" or (c == "~" and (not have or text[i - 1] in ":=")):
            return None
        else:
            cur.append(c)
            have, i = True, i + 1
    if have:
        words.append("".join(cur))
    return words


def outside(arg):
    """True for a path outside the project: absolute or with a .. part, also after an = or inside a short-option cluster."""
    parts = [arg, arg.partition("=")[2]]
    if arg[:1] == "-" and arg[1:2] != "-":
        parts += [arg[k:] for k in range(1, len(arg))]
    return any(p.startswith("/") or ".." in p.split("/") for p in parts)


def sensitive(arg):
    low = arg.lower()
    return any(mark in low for mark in SENSITIVE)


def bad_option(args, shorts, longs):
    for arg in args:
        if arg.startswith("--"):
            name = arg.split("=")[0]
            if len(name) >= 3 and any(long.startswith(name) for long in longs):
                return True
        elif arg.startswith("-") and any(ch in arg[1:] for ch in shorts):
            return True
    return False


def git_ok(args):
    if not args or args[0] in ("-c", "-C") or args[0].startswith("-"):
        return False
    sub, rest = args[0], args[1:]
    if sub in GIT_READ:
        need = GIT_NEEDS.get(sub, ())
        return set(rest[:len(need)]) == set(need) and not bad_option(rest, "O", GIT_OPTS + GIT_SUB.get(sub, ()))
    if sub == "branch":
        return all(a in ("-a", "-r", "-v", "-vv", "--list", "--show-current", "--all", "--remotes") for a in rest)
    if sub == "remote":
        return rest in ([], ["-v"])
    if sub == "tag":
        return rest[:1] in ([], ["-l"], ["--list"]) and len(rest) <= 2
    return sub == "stash" and rest == ["list"]


def gh_ok(args):
    if not args or args[0] != "api":
        return False
    method, endpoints, fields, i, rest = None, [], False, 0, args[1:]
    while i < len(rest):
        a = rest[i]
        if a in ("-X", "--method") and i + 1 < len(rest):
            method, i = rest[i + 1], i + 2
        elif a.startswith("--method="):
            method, i = a[9:], i + 1
        elif a in ("-f", "-F", "--field", "--raw-field") and i + 1 < len(rest):
            if rest[i + 1].partition("=")[2].startswith("@"):
                return False
            fields, i = True, i + 2
        elif a in ("--jq", "-q") and i + 1 < len(rest):
            if "env" in rest[i + 1].lower():
                return False
            i += 2
        elif a in GH_FLAGS:
            i += 1
        elif a.startswith("-"):
            return False
        else:
            endpoints.append(a)
            i += 1
    if len(endpoints) != 1 or "://" in endpoints[0] or "graphql" in endpoints[0].lower() or ".." in endpoints[0]:
        return False
    return (method or "").upper() == "GET" or (method is None and not fields)


def file_ok(cmd, args):
    shorts, longs = FILES[cmd]
    if bad_option(args, shorts, longs) or any(sensitive(a) or outside(a) for a in args):
        return False
    return not (cmd == "find" and any(a in FIND_BAD for a in args))


def configured(argv, commands):
    for entry in commands:
        want = split_shell(entry)
        if want and argv[:len(want)] == want:
            extra = argv[len(want):]
            if all(a and not a.startswith("-") and not sensitive(a) and not outside(a) and all(ch.isalnum() or ch in "_./:=-" for ch in a)
                   for a in extra):
                return True
    return False


def shell_ok(text, cfg):
    argv = split_shell(text) if isinstance(text, str) else None
    if not argv or "/" in argv[0] or "=" in argv[0]:
        return False
    if configured(argv, cfg.get("commands", [])):
        return True
    cmd, args = argv[0], argv[1:]
    if cmd == "git":
        return git_ok(args) and not any(sensitive(a) or outside(a) or "%" in a for a in args)
    if cmd == "gh":
        return gh_ok(args)
    return cmd in FILES and file_ok(cmd, args)


def decide(tool_name, tool_input, cfg):
    """True when the call is read-only under cfg; False means fall through to the normal prompt."""
    if not isinstance(cfg, dict) or not isinstance(tool_input, dict):
        return False
    if tool_name != "Bash" or set(tool_input) - BASH_KEYS:
        return False
    return shell_ok(tool_input.get("command"), cfg)


def load_config(root):
    try:
        with open(os.path.join(root, CONFIG), encoding="utf-8") as handle:
            cfg = json.load(handle)
        ok = isinstance(cfg, dict) and isinstance(cfg.get("commands", []), list)
        return cfg if ok else None
    except (OSError, ValueError, AttributeError):
        return None


def rules(cfg):
    """The prefix rules setup prints for Codex."""
    lines = [f"prefix_rule(pattern={json.dumps(list(p))}, decision=\"allow\")" for p in CODEX]
    lines += [f"prefix_rule(pattern={json.dumps(w)}, decision=\"allow\")" for w in map(split_shell, cfg.get("commands", [])) if w]
    return "\n".join(lines)


def main(argv):
    root = os.environ.get("CLAUDE_PROJECT_DIR") or "."
    if argv[1:3] == ["rules", "codex"]:
        print(rules(load_config(root) or {}))
        return 0
    try:
        data = json.load(sys.stdin)
        cfg = load_config(root)
        if cfg and decide(data.get("tool_name"), data.get("tool_input"), cfg):
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow",
                                                     "permissionDecisionReason": "read-only (permissions member)"}}))
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
