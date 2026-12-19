#!/usr/bin/env python3
"""Reply check, run as `python3 -I reply_hook.py`. Stop: lint the last message once. PreToolUse: lint Telegram
text and GitHub comments meant for the owner. Any doubt or error allows the action.
Stdlib only, no network, no secrets."""

import csv
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shlex
import sys

HERE = Path(__file__).resolve().parent
HANDOFF = re.compile(r"(PUSHED [0-9a-f]{7,}|BLOCKED) ")  # the last line a dispatched child sends the dispatcher
STATUS = re.compile(r"are we done|what do you need from me", re.I)  # the owner's status questions, English only
FORMAT_ASK = re.compile(r"\b(?:reply|respond|answer|output|return|write|give|send|format)\b[^\n]{0,60}?\b(?:in|as|into|to)\s+"
                        r"(?:(?:valid|plain|raw|bare)\s+)?(JSON|CSV|TSV)\b|\b(JSON|CSV|TSV)\s+only\b|\bformat\s*:\s*(JSON|CSV|TSV)\b", re.I)
NEGATION = re.compile(r"\b(?:\w+n[’']t|(?:do|does|did|is|are|was|were|ca|wo|could|would|should|must)nt|not|never|no|without)\b", re.I)
OPENING = ("what you need to do", "nothing needed from you.")
COMMENT = re.compile(r"/(?:issues|pulls)/(?:\d+/(?:comments|reviews)|comments/\d+)$")
HEREDOC = re.compile(r"\$\(\s*cat\s*<<-?\s*(['\"]?)(\w+)\1[^\n]*\n(.*?)\n[ \t]*\2[ \t]*\n?\s*\)", re.S)
BODY_FLAGS = ("-f", "-F", "--field", "--raw-field")
TEXT_KEYS = ("text", "message", "content", "body")
STOPS = ("&&", "||", ";", "|")
MAX_BYTES = 64 * 1024


def load_lint():
    spec = importlib.util.spec_from_file_location("reply_lint", HERE / "reply_lint.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def host_config(root):
    try:
        data = json.loads((root / ".claude/stack.json").read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def enabled(cfg):
    reply = cfg.get("reply")
    return not (isinstance(reply, dict) and reply.get("hook") is False)


def text_of(content):
    if isinstance(content, str):
        return content
    return "\n".join(b["text"] for b in content if isinstance(b, dict) and isinstance(b.get("text"), str))


def turns(event):
    """(kind, text) rows of the transcript: 'owner' for the owner's typed messages, 'reply' for assistant text.
    An unreadable transcript gives no rows."""
    try:
        lines = Path(event["transcript_path"]).read_text().splitlines()
    except (KeyError, TypeError, OSError, UnicodeDecodeError):
        return []
    rows = []
    for line in lines:
        try:
            entry = json.loads(line)
            kind, content = entry.get("type"), entry["message"]["content"]
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if entry.get("isSidechain"):  # a subagent's messages are not the owner's turn
            continue
        if kind == "assistant" and isinstance(content, (str, list)):
            rows.append(("reply", text_of(content)))
        elif kind == "user" and isinstance(content, (str, list)) and not entry.get("isMeta"):
            tool_result = isinstance(content, list) and any(
                isinstance(b, dict) and b.get("type") == "tool_result" for b in content)
            if not tool_result:
                rows.append(("owner", text_of(content)))
    return rows


def last_message(event, rows):
    """The last assistant message, from the event or the transcript rows."""
    text = event.get("last_assistant_message")
    if isinstance(text, str):
        return text
    replies = [text for kind, text in rows if kind == "reply"]
    return replies[-1] if replies else ""


def previous_reply(rows):
    """The assistant text of the turn before the owner's last message, or None."""
    last_owner = max((i for i, (kind, _) in enumerate(rows) if kind == "owner"), default=-1)
    if last_owner < 0:
        return None
    return next((text for kind, text in reversed(rows[:last_owner]) if kind == "reply" and text.strip()), None)


def owner_last(rows):
    return next((text for kind, text in reversed(rows) if kind == "owner"), "")


def status_question(rows):
    """True when the owner's last message asks for a status."""
    return STATUS.search(owner_last(rows)) is not None


def requested_format(rows):
    """'JSON', 'CSV' or 'TSV' when the owner's last message asks for that exact output format, else None. A request
    negated in its own clause ("don't reply in JSON") is not a request."""
    text = owner_last(rows)
    for match in FORMAT_ASK.finditer(text):
        clause = re.split(r"[.,;:!?\n]", text[:match.start(match.lastindex)])[-1]
        if not NEGATION.search(clause):
            return next((word.upper() for word in match.groups() if word), None)
    return None


def unfence(text):
    """The reply without one code fence wrapped around all of it."""
    lines = text.strip().splitlines()
    if len(lines) >= 2 and lines[0].strip().startswith("```") and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1]).strip()
    return text.strip()


def exact_format(text, fmt):
    """True when the whole reply is the format the owner asked for: one JSON object or array, or CSV or TSV rows of
    two or more fields, all the same width. Anything else is linted as usual."""
    body = unfence(text)
    try:
        if fmt == "JSON":
            return isinstance(json.loads(body), (dict, list))
        grid = list(csv.reader(io.StringIO(body), delimiter="\t" if fmt == "TSV" else ","))
    except (ValueError, csv.Error):
        return False
    return len(grid) >= 2 and len(grid[0]) >= 2 and all(len(row) == len(grid[0]) for row in grid)


def for_owner(body, cfg):
    """A comment is for the owner when it opens with the shape or mentions them."""
    first = next((x for x in body.splitlines() if x.strip()), "")
    if re.sub(r"[#*_:]", "", first).strip().lower() in OPENING:
        return True
    login = cfg.get("ownerLogin")
    return isinstance(login, str) and bool(login) and re.search(rf"@{re.escape(login)}(?![\w-])", body, re.I) is not None


def unseen(text):
    """True when the shell would still expand the text."""
    return "$" in text or "`" in text


def bash_body(command, cwd):
    """Body of a `gh api` comment post in the command, or None."""
    bodies = {}

    def keep(match):
        token = f"HEREDOC{len(bodies)}END"
        bodies[token] = match.group(3)
        return token

    try:
        lexer = shlex.shlex(HEREDOC.sub(keep, command), posix=True, punctuation_chars=True)
        lexer.whitespace_split, lexer.commenters = True, ""
        words = list(lexer)  # separators are words of their own, so `true;cd sub` still shows the cd
    except ValueError:
        return None
    for i, word in enumerate(words[:-1]):
        inside_substitution = i >= 2 and words[i - 1] == "(" and words[i - 2].endswith("$")  # $(cd x && pwd) leaves the folder alone
        if (word in ("cd", "pushd") or word.lstrip("(") == "cd") and not inside_substitution:
            return None  # the folder the post runs in is unknown
        if word != "gh" or words[i + 1] != "api":
            continue
        end = next((j for j in range(i + 2, len(words)) if words[j] in STOPS), len(words))
        args = words[i + 2:end]
        if not any(COMMENT.search(a) for a in args):
            continue
        for k, arg in enumerate(args):
            field = body_field(arg, args[k + 1] if k + 1 < len(args) else "")
            if field:
                flag, body = field
                if body.startswith("@") and flag in ("-F", "--field"):  # only typed fields read a file
                    return read_text(cwd / body[1:]) if body != "@-" else None
                body = bodies.get(body, body)
                return None if unseen(body) else body
            if arg == "--input" and k + 1 < len(args) and args[k + 1] != "-":
                try:
                    body = json.loads(read_text(cwd / args[k + 1]) or "").get("body")
                except (ValueError, AttributeError):
                    return None
                return body if isinstance(body, str) else None  # the shell never expands a file's text
    return None


def body_field(arg, value):
    """(flag, text after `body=`) when arg and the next word set the body field, else None."""
    if arg in BODY_FLAGS:
        return (arg, value[5:]) if value.startswith("body=") else None
    flag, _, rest = arg.partition("=") if arg.startswith("--") else (arg[:2], "", arg[2:])
    if flag in BODY_FLAGS and rest.startswith("body="):
        return flag, rest[5:]
    return None


def read_text(path):
    try:
        return path.read_text() if path.is_file() and path.stat().st_size <= MAX_BYTES else None
    except (OSError, UnicodeDecodeError):
        return None


def tool_text(event, cfg, cwd):
    """(text, surface) of a post meant for the owner, or None."""
    name, args = str(event.get("tool_name", "")), event.get("tool_input")
    if not isinstance(args, dict):
        return None
    if name == "Bash" and isinstance(args.get("command"), str):
        body = bash_body(args["command"], cwd)
        return (body, "github") if body and for_owner(body, cfg) else None
    low = name.lower()
    sends = re.search(r"send|reply|edit|post", low.rsplit("__", 1)[-1])
    if name.startswith("mcp__") and (("telegram" in low and sends) or ("github" in low and ("comment" in low or "review" in low))):
        body = next((args[k] for k in TEXT_KEYS if isinstance(args.get(k), str)), None)
        if not body:
            return None
        if "telegram" in low:
            return body, "telegram"
        return (body, "github") if for_owner(body, cfg) else None
    return None


def verdict(lint, text, surface, root, previous=None, status=False):
    return lint.lint(text, lint.setting("max_words", 120, 20, 400, root), lint.setting("max_lines", 3, 1, 400, root),
                     surface, previous=previous, status=status)


def run(event, env):
    root = Path(env.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or ".")
    cwd = Path(event.get("cwd") or root)
    cfg = host_config(root)
    if not enabled(cfg):
        return None
    lint, kind = load_lint(), event.get("hook_event_name")
    if kind == "Stop":
        rows = turns(event)
        text = last_message(event, rows)
        lines = [x for x in text.splitlines() if x.strip()]
        if event.get("stop_hook_active") or not lines or HANDOFF.match(lines[-1].strip()):
            return None  # a handoff line ends the message at any length
        fmt = requested_format(rows)
        if fmt and exact_format(text, fmt):
            return None  # the owner asked for this exact format, and the reply is only that
        problems = verdict(lint, text, "chat", root, previous=previous_reply(rows), status=status_question(rows))
        if not problems:
            return None
        why = ("Reply check failed. Rewrite your last message in the templated-responses shape, then send it. "
               "A format the owner requires (JSON, CSV or another exact format they named) wins over the shape, "
               "so send only that format:\n")
        return {"decision": "block", "reason": why + "\n".join(f"- {p}" for p in problems)}
    if kind == "PreToolUse":
        found = tool_text(event, cfg, cwd)
        problems = verdict(lint, *found, root) if found else []
        if problems:
            why = f"Not posted: the {found[1]} text fails the templated-responses shape. Fix, then post again:\n"
            return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                           "permissionDecisionReason": why + "\n".join(f"- {p}" for p in problems)}}
    return None


def main():
    try:
        result = run(json.loads(sys.stdin.read()), os.environ)
    except Exception:  # a broken check never blocks the owner's session
        return
    if result:
        print(json.dumps(result))


if __name__ == "__main__":
    main()
