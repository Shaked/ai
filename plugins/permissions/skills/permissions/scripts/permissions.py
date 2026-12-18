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

SQL_BAD = {"into", "insert", "update", "delete", "merge", "truncate", "drop", "alter", "create", "grant", "revoke",
           "copy", "call", "do", "execute", "vacuum", "lock", "refresh", "reindex", "cluster", "comment", "set",
           "reset", "listen", "notify", "prepare", "load", "import", "discard"}
SQL_DENY = ("pg_", "lo_", "dblink", "query_to_xml", "table_to_xml", "cursor_to_xml", "schema_to_xml",
            "database_to_xml", "set_config", "nextval", "setval", "currval", "lastval")
SQL_SYNTAX = {"in", "exists", "any", "all", "some", "as", "on", "and", "or", "not", "from", "where", "using",
              "when", "then", "else", "select", "union", "intersect", "except", "lateral", "having", "limit",
              "offset", "between", "with", "distinct", "case", "array", "row", "values", "group"}
SQL_SAFE = set("""count sum avg min max coalesce nullif greatest least lower upper length char_length substring substr
trim btrim ltrim rtrim replace concat concat_ws left right position split_part initcap abs round ceil ceiling floor mod
power sqrt now date_trunc date_part extract age to_char to_date to_timestamp make_date json_build_object
jsonb_build_object json_agg jsonb_agg string_agg array_agg json_array_length jsonb_array_length jsonb_array_elements
jsonb_array_elements_text jsonb_extract_path jsonb_extract_path_text jsonb_typeof unnest row_number rank dense_rank
lag lead first_value last_value ntile cast varchar char numeric decimal timestamp timestamptz array_length
cardinality bool_or bool_and to_json to_jsonb jsonb_object_keys json_object_keys json_typeof""".split())
CAST_TYPES = set("""int integer smallint bigint int2 int4 int8 numeric decimal real float float4 float8 text varchar char
bool boolean date time timestamp timestamptz interval json jsonb uuid""".split())
EXPLAIN = {"analyze", "analyse", "verbose", "costs", "settings", "generic_plan", "buffers", "wal", "timing", "summary",
           "memory", "serialize", "format", "text", "json", "xml", "yaml", "true", "false", "on", "off"}
SYMBOLS = "(),.*+-/%<>=!~|&^:[]@#?"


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


# ---- sql (fallback; the read-only role is the first design) ----

def sql_tokens(text):
    toks, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c in " \t\r\n\f":
            i += 1
        elif c in "'\"":
            if i and (text[i - 1].isalnum() or text[i - 1] in "&_"):
                return None
            j = i + 1
            while True:
                j = text.find(c, j)
                if j < 0:
                    return None
                if text[j + 1:j + 2] != c:
                    break
                j += 2
            body = text[i + 1:j]
            if "\\" in body or "\x00" in body:
                return None
            toks.append(("str", "") if c == "'" else ("id", body.replace('""', '"')))
            i = j + 1
        elif c == "$":
            j = i + 1
            while text[j:j + 1].isdigit():
                j += 1
            if j == i + 1 or text[i - 1:i].isalnum():
                return None
            toks.append(("sym", "$"))
            i = j
        elif c.isascii() and (c.isalnum() or c == "_"):
            j = i
            while j < n and text[j].isascii() and (text[j].isalnum() or text[j] == "_"):
                j += 1
            toks.append(("w", text[i:j].lower()) if not c.isdigit() else ("num", text[i:j]))
            i = j
        elif text[i:i + 2] in ("--", "/*") or c not in SYMBOLS + ";":
            return None
        else:
            toks.append(("sym", c))
            i += 1
    return toks


def func_ok(toks, i):
    kind, name = toks[i]
    if i and toks[i - 1] == ("sym", "."):
        if i < 2 or toks[i - 2][1].lower() != "pg_catalog":
            return False
    low = name.lower()
    return not low.startswith(SQL_DENY) and name in SQL_SAFE


def casts_ok(toks):
    """Every '::' is followed by a built-in type name, not a schema-qualified one; ::regclass and anything else falls through."""
    for i in range(len(toks) - 1):
        if toks[i] == ("sym", ":") and toks[i + 1] == ("sym", ":"):
            after = toks[i + 2] if i + 2 < len(toks) else None
            if after is None or after[0] != "w" or after[1] not in CAST_TYPES:
                return False
            if i + 3 < len(toks) and toks[i + 3] == ("sym", "."):
                return False
    return True


def select_ok(toks):
    if not toks or toks[0] not in (("w", "select"), ("w", "with")):
        return False
    if not casts_ok(toks):
        return False
    for i, (kind, value) in enumerate(toks):
        nxt = toks[i + 1] if i + 1 < len(toks) else None
        if kind == "w":
            if value in SQL_BAD or (value in ("share", "key", "no") and i and toks[i - 1] == ("w", "for")):
                return False
        if kind in ("w", "id") and nxt == ("sym", "(") and not (kind == "w" and value in SQL_SYNTAX):
            after_paren = i and toks[i - 1] == ("sym", ")") and value in ("over", "filter")
            if not after_paren and not func_ok(toks, i):
                return False
    return True


def sql_ok(text):
    toks = sql_tokens(text) if isinstance(text, str) and len(text) < 20000 else None
    if not toks:
        return False
    if toks[-1] == ("sym", ";"):
        toks = toks[:-1]
    if not toks or ("sym", ";") in toks or toks[0][0] != "w":
        return False
    if toks[0][1] == "show":
        return len(toks) > 1 and all(k == "w" or (k, v) == ("sym", ".") for k, v in toks)
    if toks[0][1] == "explain":
        rest = toks[1:]
        if rest[:1] == [("sym", "(")]:
            if ("sym", ")") not in rest:
                return False
            close = rest.index(("sym", ")"))
            if not all(t == ("sym", ",") or (t[0] == "w" and t[1] in EXPLAIN) for t in rest[1:close]):
                return False
            rest = rest[close + 1:]
        else:
            while rest[:1] and rest[0][0] == "w" and rest[0][1] in ("analyze", "analyse", "verbose"):
                rest = rest[1:]
        return select_ok(rest)
    return select_ok(toks)


def plain(value):
    """An extra tool input is a number, a boolean or a word of letters, digits and _ . : - only."""
    if isinstance(value, str):
        return all(c.isascii() and (c.isalnum() or c in "_.:-") for c in value)
    return isinstance(value, int)


def sql_tool_ok(name, tool_input, cfg):
    field = cfg.get("sql", {}).get("tools", {}).get(name)
    if not field or not isinstance(tool_input, dict):
        return False
    if not all(plain(v) for k, v in tool_input.items() if k != field):
        return False
    value = tool_input.get(field)
    if isinstance(value, list):
        return bool(value) and all(sql_ok(v) for v in value)
    return sql_ok(value)


def decide(tool_name, tool_input, cfg):
    """True when the call is read-only under cfg; False means fall through to the normal prompt."""
    if not isinstance(cfg, dict) or not isinstance(tool_input, dict):
        return False
    if tool_name == "Bash":
        if set(tool_input) - BASH_KEYS:
            return False
        return shell_ok(tool_input.get("command"), cfg)
    return sql_tool_ok(tool_name, tool_input, cfg)


def load_config(root):
    try:
        with open(os.path.join(root, CONFIG), encoding="utf-8") as handle:
            cfg = json.load(handle)
        sql = cfg.get("sql", {})
        ok = isinstance(cfg, dict) and isinstance(cfg.get("commands", []), list) and isinstance(sql, dict)
        return cfg if ok and isinstance(sql.get("tools", {}), dict) else None
    except (OSError, ValueError, AttributeError):
        return None


def rules(host, cfg):
    """The exact rules setup shows the owner. claude: settings allow entries. codex: prefix rules, printed."""
    role = cfg.get("sql", {}).get("role")
    if host == "claude":
        return json.dumps({"permissions": {"allow": [role] if role else []}}, indent=2)
    lines = [f"prefix_rule(pattern={json.dumps(list(p))}, decision=\"allow\")" for p in CODEX]
    lines += [f"prefix_rule(pattern={json.dumps(w)}, decision=\"allow\")" for w in map(split_shell, cfg.get("commands", [])) if w]
    return "\n".join(lines)


def main(argv):
    root = os.environ.get("CLAUDE_PROJECT_DIR") or "."
    if argv[1:2] == ["rules"] and argv[2:3] in (["claude"], ["codex"]):
        print(rules(argv[2], load_config(root) or {}))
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
