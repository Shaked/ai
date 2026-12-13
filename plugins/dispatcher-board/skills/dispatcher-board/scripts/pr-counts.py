#!/usr/bin/env python3
"""Size of a branch against origin/main: files, lines and words of the files it changes, and md_words (the .md
words under plugins/, counted as evals/test_words_budget.py counts them), before (origin/main) and after (the branch).

Read only: git reads the clone and nothing is written. Standard library only. Run with `python3 -I` from the clone.
Usage: pr-counts.py <branch>
Refusals print one fixed line, ERR:<reason>, and exit 1. Errors never echo the typed argument.
"""

import json
import re
import subprocess
import sys

BASE = "origin/main"
NAME = re.compile(r"[\w./-]+")
PRINTABLE = re.compile(rb"[\x21-\x7e]")


def refuse(code):
    print(f"ERR:{code}")
    sys.exit(1)


def git(*args):
    """Raw stdout of one read-only git command, None when it fails."""
    try:
        return subprocess.run(["git", *args], capture_output=True, check=True, stdin=subprocess.DEVNULL,
                              timeout=120).stdout
    except (OSError, subprocess.SubprocessError):
        return None


def commit(name):
    out = git("rev-parse", "--verify", "--quiet", f"{name}^{{commit}}")
    return out.decode().strip() if out else None


def blob(ref, path):
    return git("cat-file", "blob", f"{ref}:{path}")


def counts(data):
    """(lines, words); a word is a run of non-space bytes holding a printable ASCII byte, as the budget test counts."""
    lines = data.count(b"\n") + (0 if not data or data.endswith(b"\n") else 1)
    return lines, sum(1 for token in data.split() if PRINTABLE.search(token))


def md_words(ref):
    budget = blob(ref, "evals/words-budget.json")
    try:
        settings = json.loads(budget) if budget is not None else {}
    except ValueError:
        refuse("budget")
    excluded = settings.get("excluded", []) if isinstance(settings, dict) else []
    listed = git("ls-tree", "-r", "-z", "--name-only", ref, "--", "plugins")
    if listed is None:
        refuse("git")
    total = 0
    for path in listed.decode().split("\0"):
        if path.endswith(".md") and path.split("/")[1] not in excluded:
            total += counts(blob(ref, path) or b"")[1]
    return total


def main(argv):
    if len(argv) != 1 or not NAME.fullmatch(argv[0]) or ".." in argv[0] or argv[0].startswith("-"):
        refuse("usage")
    head, base = commit(argv[0]), commit(BASE)
    if head is None:
        refuse("branch")
    if base is None:
        refuse("base")
    diff = git("diff", "--name-only", "-z", "--no-renames", f"{base}...{head}")
    if diff is None:
        refuse("git")
    paths = [path for path in diff.decode().split("\0") if path]
    sums = {base: [0, 0], head: [0, 0]}
    for path in paths:
        for ref in (base, head):
            data = blob(ref, path)
            if data is not None:
                sums[ref] = [total + part for total, part in zip(sums[ref], counts(data))]
    (lines_before, words_before), (lines_after, words_after) = sums[base], sums[head]
    md_before, md_after = md_words(base), md_words(head)
    print(f"files changed: {len(paths)}")
    print(f"lines: {lines_before} before, {lines_after} after, {lines_after - lines_before:+d}")
    print(f"words: {words_before} before, {words_after} after, {words_after - words_before:+d}")
    print(f"md_words: {md_before} before, {md_after} after, {md_after - md_before:+d}")


if __name__ == "__main__":
    main(sys.argv[1:])
