#!/usr/bin/env python3
"""Reply check for Claude Code hooks. Run as `python3 -I reply_hook.py`. Stdlib only, no network, no secrets.

Stop: lint the last message once and ask for a rewrite when it fails the shape.
PreToolUse: lint Telegram text and GitHub comments meant for the owner before they are posted.
Any doubt or error allows the action and prints nothing.
"""

import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import sys

HERE = Path(__file__).resolve().parent
OFF = ("0", "off", "false", "no")
HANDOFF = re.compile(r"(PUSHED|BLOCKED)\b")  # the last line a dispatched child sends the dispatcher
OPENING = ("what you need to do", "nothing needed from you.")
COMMENT = re.compile(r"/(?:issues|pulls)/(?:\d+/(?:comments|reviews)|comments/\d+)$")
HEREDOC = re.compile(r"\$\(\s*cat\s*<<-?\s*(['\"]?)(\w+)\1[^\n]*\n(.*?)\n[ \t]*\2[ \t]*\n?\s*\)", re.S)
BODY_FLAGS = ("-f", "-F", "--field", "--raw-field")
TEXT_KEYS = ("text", "message", "content", "body")
STOPS = ("&&", "||", ";", "|")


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


def enabled(cfg, env):
    if env.get("REPLY_HOOK", "").strip().lower() in OFF:
        return False
    reply = cfg.get("reply")
    return not (isinstance(reply, dict) and reply.get("hook") is False)


def last_message(event):
    """Text of the turn's last assistant message, from the event or else the transcript."""
    text = event.get("last_assistant_message")
    if isinstance(text, str):
        return text
    try:
        lines = Path(event["transcript_path"]).read_text().splitlines()
    except (KeyError, TypeError, OSError):
        return ""
    for line in reversed(lines):
        try:
            entry = json.loads(line)
            content = entry["message"]["content"] if entry.get("type") == "assistant" else None
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return "\n".join(b["text"] for b in content if isinstance(b, dict) and isinstance(b.get("text"), str))
    return ""


def for_owner(body, cfg):
    """A GitHub comment is meant for the owner when it uses the shape's opening or mentions the owner."""
    first = next((x for x in body.splitlines() if x.strip()), "")
    if re.sub(r"[#*_:]", "", first).strip().lower() in OPENING:
        return True
    login = cfg.get("ownerLogin")
    return isinstance(login, str) and bool(login) and re.search(rf"@{re.escape(login)}(?![\w-])", body, re.I) is not None


def unseen(text):
    """True when the shell would still expand the text, so the hook cannot see what is posted."""
    return "$" in text or "`" in text


def bash_body(command, cwd):
    """Body of a `gh api` comment post in the command, or None."""
    bodies = {}

    def keep(match):
        token = f"HEREDOC{len(bodies)}END"
        bodies[token] = match.group(3)
        return token

    try:
        words = shlex.split(HEREDOC.sub(keep, command))
    except ValueError:
        return None
    for i, word in enumerate(words[:-1]):
        if word != "gh" or words[i + 1] != "api":
            continue
        end = next((j for j in range(i + 2, len(words)) if words[j] in STOPS), len(words))
        args = words[i + 2:end]
        if not any(COMMENT.search(a) for a in args):
            continue
        for k, arg in enumerate(args[:-1]):
            value = args[k + 1]
            if arg in BODY_FLAGS and value.startswith("body="):
                body = value[5:]
                if body.startswith("@") and arg in ("-F", "--field"):  # only typed fields read a file
                    return read_text(cwd / body[1:]) if body != "@-" else None
                body = bodies.get(body, body)
                return None if unseen(body) else body
            if arg == "--input" and value != "-":
                try:
                    body = json.loads((cwd / value).read_text()).get("body")
                except (OSError, ValueError, AttributeError):
                    return None
                return body if isinstance(body, str) and not unseen(body) else None
    return None


def read_text(path):
    try:
        return path.read_text()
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
    if name.startswith("mcp__") and ("telegram" in low or ("github" in low and ("comment" in low or "review" in low))):
        body = next((args[k] for k in TEXT_KEYS if isinstance(args.get(k), str)), None)
        if not body:
            return None
        if "telegram" in low:
            return body, "telegram"
        return (body, "github") if for_owner(body, cfg) else None
    return None


def verdict(lint, text, surface, root):
    return lint.lint(text, lint.setting("max_words", 120, 20, 400, root), lint.setting("max_lines", 3, 1, 400, root), surface)


def run(event, env):
    root = Path(env.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or ".")
    cfg = host_config(root)
    if not enabled(cfg, env):
        return None
    lint, kind = load_lint(), event.get("hook_event_name")
    if kind == "Stop":
        text = last_message(event)
        lines = [x for x in text.splitlines() if x.strip()]
        if event.get("stop_hook_active") or not lines or HANDOFF.match(lines[-1].strip()):
            return None
        problems = verdict(lint, text, "chat", root)
        if not problems:
            return None
        why = "Reply check failed. Rewrite your last message in the templated-responses shape, then send it:\n"
        return {"decision": "block", "reason": why + "\n".join(f"- {p}" for p in problems)}
    if kind == "PreToolUse":
        found = tool_text(event, cfg, root)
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
