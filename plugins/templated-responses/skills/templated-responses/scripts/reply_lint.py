#!/usr/bin/env python3
"""Lint an owner reply on stdin: one line per problem, exit 1 if any. Host .claude/stack.json may set reply.max_words and max_lines."""
import json
import re
import sys
from pathlib import Path

LINK = re.compile(r"\[([^\]]+)\]\(\S+?\)")
LABEL = re.compile(r"#\d+|\b(?i:ticket|task|item|issue|pr|pull request)\s+\d+\b|\b[A-Z]{2,}-\d{2,}\b")
STEP = re.compile(r"\d+[.)]\s+\S")
CHECKED = re.compile(r"\bchecked\b", re.I)


def setting(name, default, low, high, root=Path(".")):
    try:
        return min(max(int(json.loads((root / ".claude/stack.json").read_text())["reply"][name]), low), high)
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return default


def lint(text, limit=120, lines=3):
    raw = text.splitlines()
    cut = next((i for i, x in enumerate(raw) if x.strip().lower().startswith("<details")), len(raw))
    above = [x.strip() for x in raw[:cut] if x.strip()]
    if not above:
        return ["reply is empty"]
    rest, problems = above[1:], []
    head = re.sub(r"[#*_:]", "", above[0]).strip().lower()
    if head == "what you need to do":
        steps = []
        while rest and STEP.match(rest[0]):
            steps.append(rest.pop(0))
        if not steps:
            problems.append("no numbered steps")
        problems += [f"step has no link: {s}" for s in steps if not LINK.search(s)]
    elif head != "nothing needed from you.":
        problems.append("open with 'What you need to do' or 'Nothing needed from you.'")
    if sum(not LINK.fullmatch(x) for x in rest) > lines:
        problems.append(f"more than {lines} what-happened lines")
    problems += [f"no checked label or link: {x}"
                 for x in rest if not (CHECKED.search(x) or LINK.search(x))]
    if len(" ".join(above).split()) > limit:
        problems.append(f"over {limit} words above Details")
    fenced = False
    for line in raw:
        if line.strip().startswith("```"):
            fenced = not fenced
        elif not fenced:
            problems += [f"name it in words: {m.group(0)}" for m in unnamed(line)]
    return problems


def unnamed(line):
    text = LINK.sub(lambda k: f"[{k.group(1)}]", line)  # visible text only
    for m in LABEL.finditer(text):
        box = next((k for k in re.finditer(r"\[([^\]]*)\]", text) if k.start() <= m.start() < k.end()), None)
        if not (re.match(r"\s*\(", text[m.end():]) or (box and len(box.group(1).split()) > 2)):
            yield m


if __name__ == "__main__":
    problems = lint(sys.stdin.read(), setting("max_words", 120, 20, 400), setting("max_lines", 3, 1, 400))
    if problems:
        print("\n".join(problems))
    sys.exit(bool(problems))
