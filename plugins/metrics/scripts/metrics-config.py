"""Project values for the metrics skills: app, repo, siteUrl, ingestUrl. Stdlib only, no network. Run with python3 -I.

The file is `.claude/metrics.json` in the project: `--config <file>` when given, else $CLAUDE_PROJECT_DIR, else the first
one found walking up from the working folder to the folder that has `.git`. `repo` falls back to `repo` in `.claude/stack.json`.
Exit 0 when all four are set, 1 when one is missing (the output says which), 2 when a file is broken: bad JSON, a key
that is not one of the four, a value that is not one line, or a repo or URL that is not plain.
"""

import json
import os
import re
import sys
from urllib.parse import urlsplit

KEYS = ("app", "repo", "siteUrl", "ingestUrl")
URL_KEYS = ("siteUrl", "ingestUrl")
# GitHub owner, then a name that is not "." or "..". fullmatch, so a trailing newline never passes.
REPO = re.compile(r"[A-Za-z0-9-]+/(?!\.\.?\Z)[A-Za-z0-9_.-]+")
# Control characters and the Unicode line breaks: a value holding one would print as more than one line.
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")
FILE = os.path.join(".claude", "metrics.json")
STACK = os.path.join(".claude", "stack.json")


class ConfigError(Exception):
    pass


def read_optional(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (OSError, UnicodeDecodeError) as error:
        raise ConfigError(f"{path} cannot be read ({type(error).__name__})")


def parse(text, path):
    try:
        raw = json.loads(text)
    except ValueError as error:
        raise ConfigError(f"{path} is not valid JSON ({error})")
    if not isinstance(raw, dict):
        raise ConfigError(f"{path} must hold a JSON object")
    return raw


def url_problem(value):
    """Why a URL value is not a plain https address with a host, or None. The value itself is never printed."""
    if not value.startswith("https://"):
        return "must start with https://"
    try:
        parts = urlsplit(value)
        host = parts.hostname
        parts.port  # raises ValueError when the port is not a number
    except ValueError:  # the parser's message can echo the URL, so it is not shown
        return "must name a host, with no user name or password"
    if not host or "@" in parts.netloc:
        return "must name a host, with no user name or password"
    return None


def build(raw, path=FILE, fallback_repo=""):
    """The four values from a parsed file. A missing value is the empty string."""
    for key in raw:
        if key not in KEYS:
            raise ConfigError(f"{json.dumps(key)} in {path} is not a known key (use {', '.join(KEYS)})")
    for key in KEYS:
        value = raw.get(key)
        if key in raw and (not isinstance(value, str) or not value.strip()):
            raise ConfigError(f'"{key}" in {path} must be a non-empty string')
        if key in raw and CONTROL.search(value):
            raise ConfigError(f'"{key}" in {path} must be one line')
    for key in URL_KEYS:
        problem = url_problem(raw[key]) if key in raw else None
        if problem:
            raise ConfigError(f'"{key}" in {path} {problem}')
    config = {key: raw.get(key, "") for key in KEYS}
    config["repo"] = config["repo"] or fallback_repo
    if config["repo"] and not REPO.fullmatch(config["repo"]):
        raise ConfigError(f'"repo" in {path} must look like owner/name (this is "{config["repo"]}")')
    return config


def stack_repo(root):
    """`repo` from .claude/stack.json next to the config; a missing or odd file gives nothing."""
    path = os.path.join(root, STACK)
    try:
        text = read_optional(path)
        raw = parse(text, path) if text is not None else {}
    except ConfigError:
        return ""
    repo = raw.get("repo")
    return repo if isinstance(repo, str) and not CONTROL.search(repo) else ""


def find_root(cwd, env):
    """The project folder: $CLAUDE_PROJECT_DIR, else the first folder walking up that holds the config or `.git`."""
    if env.get("CLAUDE_PROJECT_DIR"):
        return env["CLAUDE_PROJECT_DIR"]
    path = os.path.abspath(cwd)
    while True:
        if os.path.exists(os.path.join(path, FILE)) or os.path.exists(os.path.join(path, ".git")):
            return path
        parent = os.path.dirname(path)
        if parent == path:
            return os.path.abspath(cwd)
        path = parent


def load(cwd=None, env=None, file=None):
    cwd = cwd or os.getcwd()
    env = os.environ if env is None else env
    if file:
        path = os.path.join(cwd, file)
        text = read_optional(path)
        if text is None:
            raise ConfigError(f"{path} does not exist (named with --config)")
        return build(parse(text, path), path)
    root = find_root(cwd, env)
    path = os.path.join(root, FILE)
    text = read_optional(path)
    return build(parse(text, path) if text is not None else {}, path, stack_repo(root))


def main(argv=None, cwd=None, env=None):
    argv = sys.argv[1:] if argv is None else argv
    file = None
    if argv[:1] == ["--config"]:
        if len(argv) != 2:
            print("metrics-config: --config takes exactly one file", file=sys.stderr)
            return 2
        file = argv[1]
    elif argv:
        print(f"metrics-config: unknown option {argv[0]}", file=sys.stderr)
        return 2
    try:
        config = load(cwd, env, file)
    except ConfigError as error:
        print(f"metrics-config: {error}", file=sys.stderr)
        return 2
    for key in KEYS:
        print(f"{key}: {config[key] or '(not set)'}")
    missing = [key for key in KEYS if not config[key]]
    if missing:
        print(f"Set {', '.join(missing)} in {FILE}.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
