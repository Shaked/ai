#!/usr/bin/env python3
"""Build and send one short Telegram message. Run as `python3 -I notify.py`. Stdlib only.

Prints `notify sent`, `notify skipped: <reason>` or `notify failed: <status or class>`. Never prints the token
or chat id. NOTIFY_DRY_RUN=1 sends nothing.
"""

import argparse
import html
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

API = "https://api.telegram.org"  # the only host messages go to; no setting changes it
GITHUB_API = "https://api.github.com"  # actions transport: GET of the workflow's own runs only
HOSTING = "github.com"  # link allowlist only, never called
KINDS = ("status", "needs-you", "handoff", "incident")
EMOJI = {"status": "✅", "needs-you": "\U0001F64B", "handoff": "\U0001F4E6", "incident": "\U0001F6A8"}
STATUS_HEADLINES = {
    "deploy-live": "Production is live", "preview-ready": "Preview is ready",
    "review-started": "Review started", "pr-merged": "PR merged",
    "release-published": "Release published", "issue-closed": "Issue closed",
}
ASK_HEADLINES = {"issue": "An issue needs you", "pr": "A PR needs you"}  # never from config
DEFAULTS = {
    "enabled": False, "tokenEnv": "TELEGRAM_BOT_TOKEN", "chatEnv": "TELEGRAM_CHAT_ID",
    "appName": "", "siteUrl": "", "previewUrl": "", "transport": "actions",
    "kinds": {"needs-you": True, "incident": True, "handoff": False, "status": False, "deploy": False},
    "labels": {}, "settleSeconds": 300, "quietHours": None,
    "quietMode": {"incident": "loud", "needs-you": "silent", "handoff": "silent", "status": "skip"},
    "rate": {"perHour": 6, "perItemPerDay": 1}, "headlines": {},
}
SHARED = ("repo", "ownerLogin", "ownerName")
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]+")
INVISIBLE = re.compile(r"[\u00ad\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]")
SCRUB = [
    (re.compile(r"[0-9]{6,}:[A-Za-z0-9_-]{20,}"), "[hidden]"),
    (re.compile(r"(?:gh[pousr]_|github_pat_|sk-|xox[a-z]-)\S+"), "[hidden]"),
    (re.compile(r"session_\w+"), "[hidden]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[email]"),
    (re.compile(r"(?<![\w/])@[A-Za-z0-9-]+"), "[user]"),
    (re.compile(r"(?:~|/home|/Users|/tmp|/root)/\S*"), "[path]"),
    (re.compile(r"-?[0-9]{9,}"), "[number]"),
]


SECRET_PARAM = re.compile(r"[?&#;](?:[\w-]*(?:token|key|secret|pass|auth|sig|code|session|chat)[\w-]*)=", re.I)


class ConfigError(Exception):
    pass


def clean(value, limit):
    text = (value or "").encode("utf-8", "ignore").decode()  # drops lone surrogates
    text = CONTROL.sub(" ", INVISIBLE.sub("", unicodedata.normalize("NFKC", text))).strip()
    text = re.sub(r"\s+", " ", text)
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def secret_values(cfg, env):
    """Token and chat id, and their parts, longest first; read only to hide them."""
    found = set()
    for name in (cfg["tokenEnv"], cfg["chatEnv"], "GITHUB_TOKEN"):
        value = env.get(name, "")
        parts = (value, value.split(":", 1)[-1], value.split("_", 1)[-1], value.lstrip("-"), value.removeprefix("-100"))
        for part in parts:
            if len(part) >= 6:
                found.add(part)
    return sorted(found, key=len, reverse=True)


def scrub(value, limit, names=(), secrets=()):
    text = clean(value, 1000)
    for secret in secrets:
        text = text.replace(secret, "[hidden]")
    for pattern, repl in SCRUB:
        text = pattern.sub(repl, text)
    for name in filter(None, names):
        text = re.sub(rf"\b{re.escape(name)}\b", "[user]", text, flags=re.IGNORECASE)
    return clean(text, limit)


def https_host(url, secrets=()):
    """Host of a plain https URL; None with userinfo, a port, spaces, backslashes or secret-shaped text."""
    url = url or ""
    try:
        url.encode("utf-8")
    except UnicodeEncodeError:
        return None
    if len(url) > 500:
        return None
    if any(secret in u for secret in secrets for u in (url, urllib.parse.unquote(url))):
        return None
    if any(SECRET_PARAM.search(u) or any(p.search(u) for p, _ in SCRUB[:4]) for u in (url, urllib.parse.unquote(url))):
        return None
    if CONTROL.search(url) or INVISIBLE.search(url) or re.search(r"[\s\\]", url):
        return None
    try:
        p = urllib.parse.urlsplit(url)
        if p.username or p.password or p.port not in (None, 443):
            return None
    except ValueError:
        return None
    return p.hostname if p.scheme == "https" and p.hostname else None


def same_type(value, default):
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, int):
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, type(default))


def allow_keys(node, path):
    if isinstance(node, dict):
        for key, value in node.items():
            if key.startswith("allow"):
                raise ConfigError(f"{path}{key}")
            allow_keys(value, f"{path}{key}.")
    elif isinstance(node, list):
        for value in node:
            allow_keys(value, path)


def load_config(path):
    try:
        data = json.loads(Path(path).read_text()) if Path(path).is_file() else {}
    except (OSError, ValueError, RecursionError):
        raise ConfigError("file")
    if not isinstance(data, dict) or not isinstance(data.get("telegram", {}), dict):
        raise ConfigError("telegram")
    allow_keys({k: None for k in data}, "")
    tg = data.get("telegram", {})
    try:
        allow_keys(tg, "telegram.")
    except RecursionError:
        raise ConfigError("telegram")
    cfg = json.loads(json.dumps(DEFAULTS))
    for key, value in tg.items():
        if key not in DEFAULTS:
            raise ConfigError(f"telegram.{key}")
        ok = value is None or isinstance(value, dict) if key == "quietHours" else same_type(value, cfg[key])
        if not ok:
            raise ConfigError(f"telegram.{key}")
        if isinstance(cfg[key], dict) and key not in ("labels", "headlines"):
            if not set(value) <= set(cfg[key]) or not all(same_type(v, cfg[key][k]) for k, v in value.items()):
                raise ConfigError(f"telegram.{key}")
            cfg[key].update(value)
        else:
            cfg[key] = value
    if "deploy" not in (tg.get("kinds") or {}):
        cfg["kinds"]["deploy"] = cfg["kinds"]["status"]  # unset: deploy follows status
    for key in SHARED:
        cfg[key] = data.get(key, "") if isinstance(data.get(key, ""), str) else ""
    for key in ("tokenEnv", "chatEnv"):
        if not re.fullmatch(r"TELEGRAM_[A-Z0-9_]{1,50}", str(cfg[key])):
            raise ConfigError(f"telegram.{key}")
    for key in ("siteUrl", "previewUrl"):
        if cfg[key] and not https_host(cfg[key]):
            raise ConfigError(f"telegram.{key}")
    if cfg["transport"] not in ("actions", "direct"):
        raise ConfigError("telegram.transport")
    if set(cfg["quietMode"].values()) - {"loud", "silent", "skip"}:
        raise ConfigError("telegram.quietMode")
    if not all(isinstance(v, str) for v in cfg["headlines"].values()):
        raise ConfigError("telegram.headlines")
    quiet = cfg["quietHours"]
    if quiet is not None:
        try:
            assert set(quiet) == {"start", "end", "tz"}
            ZoneInfo(quiet["tz"])
            assert all(re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", quiet[k]) for k in ("start", "end"))
        except Exception:
            raise ConfigError("telegram.quietHours")
    app = cfg["appName"] or cfg["repo"].rsplit("/", 1)[-1]
    cfg["app"] = clean(app, 40) or "app"
    cfg["hosts"] = {HOSTING} | {https_host(cfg[k]) for k in ("siteUrl", "previewUrl") if cfg[k]}
    cfg["secrets"] = []
    return cfg


def link(url, label, cfg, plain):
    label = clean(label, 200)
    ok = https_host(url, cfg["secrets"]) in cfg["hosts"]
    if plain:
        return f"{label} {url}" if ok else label
    return f'<a href="{html.escape(url)}">{html.escape(label)}</a>' if ok else html.escape(label)


def gate(args):
    """The kinds key that gates a send: `deploy` for production-live status."""
    return "deploy" if args.kind == "status" and args.headline_key == "deploy-live" else args.kind


def build(cfg, args, plain=False):
    """Return the message text, at most five lines."""
    hide = {"names": (cfg["ownerLogin"], cfg["ownerName"]), "secrets": cfg["secrets"]}
    esc = (lambda s: s) if plain else html.escape
    title = scrub(args.title, 120, **hide)
    kind = args.kind
    if kind in ("status", "needs-you"):
        if kind == "needs-you":
            headline = ASK_HEADLINES.get(args.headline_key or "issue")
        else:
            merged = {**STATUS_HEADLINES, **cfg["headlines"]}
            headline = None if args.headline_key in ASK_HEADLINES else merged.get(args.headline_key)
        if not headline:
            raise ValueError("headline-key")
        headline = clean(headline, 60)
    elif kind == "handoff":
        headline = clean("Handoff: " + title, 120)
    else:
        headline = title
    app = cfg["app"] if plain else f"<b>{html.escape(cfg['app'])}</b>"
    lines = [f"{EMOJI[kind]} {app} · {link(args.url, headline, cfg, plain)}"]
    if kind == "status":
        commit = re.sub(r"[^0-9a-f]", "", (args.commit or "").lower())[:7]
        lines.append(esc(f"{commit} {title}".strip()))
    elif kind == "needs-you":
        lines.append(esc(f"Needs you: {scrub(args.line, 120, **hide) or 'open it and answer'}"))
    else:
        fact = scrub(args.line, 200 if kind == "handoff" else 120, **hide)
        if fact:
            lines.append(esc(fact))
        if args.needs:
            lines.append(esc("Needs you: " + scrub(args.needs, 120, **hide)))
    extra = [] if kind == "needs-you" else [link(u, https_host(u, cfg["secrets"]) or "link", cfg, plain) for u in args.link[:3]]
    if extra:
        lines.append(" · ".join(extra))
    return "\n".join(line for line in lines if line.strip())[:4000]


def state_path(env):
    base = env.get("XDG_STATE_HOME", "")
    if not os.path.isabs(base):  # a relative value would write inside the working directory
        base = str(Path.home() / ".local" / "state")
    return Path(base) / "telegram-updates" / "sent.jsonl"


def read_state(path, now):
    try:
        lines = path.read_text().splitlines()
    except (OSError, ValueError):
        return []
    rows = []
    for line in lines:
        try:
            row = json.loads(line)
            key, t = str(row["key"]), float(row["time"])
        except (ValueError, KeyError, TypeError, OverflowError):
            continue
        if math.isfinite(t) and 0 < t <= now + 60:
            rows.append((key, t))
    return rows


def write_state(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        try:
            handle.write("".join(json.dumps({"key": k, "time": int(t)}) + "\n" for k, t in rows))
            handle.close()
            os.chmod(handle.name, 0o600)
            os.replace(handle.name, path)
        except BaseException:
            handle.close()
            os.unlink(handle.name)
            raise


def limit_reason(cfg, kind, key, rows, now, per_item=True):
    if any(k == key for k, _ in rows):
        return "duplicate"
    item = key.rsplit(":", 1)[0] + ":"
    if per_item and sum(1 for k, t in rows if k.startswith(item) and now - t < 86400) >= cfg["rate"]["perItemPerDay"]:
        return "rate"
    recent = sum(1 for k, t in rows if not k.startswith("incident:") and now - t < 3600)
    if kind != "incident" and recent >= cfg["rate"]["perHour"]:
        return "rate"
    return None


def quiet_mode(cfg, kind, now):
    quiet = cfg["quietHours"]
    if not quiet:
        return "loud"
    local = datetime.fromtimestamp(now, ZoneInfo(quiet["tz"])).strftime("%H:%M")
    start, end = quiet["start"], quiet["end"]
    inside = start <= local < end if start <= end else (local >= start or local < end)
    return cfg["quietMode"].get(kind, "skip") if inside else "loud"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def post(token, method, fields):
    """POST to the Bot API. Returns (status, json body). Never follows redirects."""
    body = urllib.parse.urlencode(fields).encode()
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    request = urllib.request.Request(f"{API}/bot{token}/{method}", data=body, headers=headers)
    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(request, timeout=15) as response:
            return response.status, as_json(response.read())
    except urllib.error.HTTPError as error:
        return error.code, as_json(error.read())


def as_json(raw):
    """The reply body as a dict, {} when not JSON; a 200 counts as sent."""
    try:
        body = json.loads(raw or b"{}")
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def deliver(sender, token, chat, html_text, plain_text, silent):
    fields = {"chat_id": chat, "text": html_text, "parse_mode": "HTML",
              "disable_notification": "true" if silent else "false",
              "link_preview_options": '{"is_disabled": true}'}
    status, body = sender(token, "sendMessage", fields)
    if status == 400 and "parse" in str((body or {}).get("description", "")).lower():
        fields["text"] = plain_text
        del fields["parse_mode"]
        status, body = sender(token, "sendMessage", fields)
    return status


def github_get(path, token):
    """GET one GitHub API path; the parsed JSON. Raises on any failure. Never follows redirects."""
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
               "User-Agent": "telegram-updates", "Authorization": f"Bearer {token}"}
    request = urllib.request.Request(f"{GITHUB_API}/{path}", headers=headers, method="GET")
    with urllib.request.build_opener(NoRedirect).open(request, timeout=15) as response:
        return json.loads(response.read(20_000_000))


def run_time(value):
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return (moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).timestamp()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def run_rows(env, key, now, fetch):
    """(key, time) rows of this workflow's successful runs in two days; None when unreadable.

    A run named `notify <key>` counts for key, and so does a successful earlier attempt of this run.
    """
    repo, token = env.get("GITHUB_REPOSITORY", ""), env.get("GITHUB_TOKEN", "")
    workflow = env.get("NOTIFY_WORKFLOW_FILE", "") or "notify-dispatch.yml"
    run_id, attempt = env.get("GITHUB_RUN_ID", ""), env.get("GITHUB_RUN_ATTEMPT", "") or "1"
    # Outside a workflow run: fail safe, there is no run list.
    if not (env.get("GITHUB_ACTIONS") == "true" and re.fullmatch(r"[0-9]{1,20}", run_id)
            and re.fullmatch(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}", repo) and ".." not in repo and token
            and re.fullmatch(r"[A-Za-z0-9_.-]{1,100}\.ya?ml", workflow)
            and re.fullmatch(r"[1-9][0-9]?", attempt)):
        return None
    since = datetime.fromtimestamp(now - 2 * 86400, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = []
    try:
        for number in range(1, int(attempt)):
            if fetch(f"repos/{repo}/actions/runs/{run_id}/attempts/{number}", token).get("conclusion") == "success":
                rows.append((key, now))
        for page in range(1, 11):
            data = fetch(f"repos/{repo}/actions/workflows/{workflow}/runs?status=success&per_page=100"
                         f"&page={page}&created=%3E%3D{since}", token)
            runs = data.get("workflow_runs")
            if not isinstance(runs, list):
                return None
            for run in runs:
                name, t = run.get("display_title"), run_time(run.get("created_at"))
                if str(run.get("id")) == run_id or run.get("conclusion") != "success" or t is None:
                    continue
                if isinstance(name, str) and name.startswith("notify ") and math.isfinite(t) and t <= now + 60:
                    rows.append((name[len("notify "):], t))
            if len(runs) < 100:
                return rows
    except Exception:  # never print the error: it can hold the request
        return None
    return None  # more runs than read: fail safe


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError("args")


def parse(argv):
    p = Parser(description="Send one short Telegram message.")
    p.add_argument("--kind", required=True, choices=KINDS)
    p.add_argument("--item", required=True)
    p.add_argument("--title", default="")
    p.add_argument("--url", default="")
    p.add_argument("--line", default="")
    p.add_argument("--needs", default="")
    p.add_argument("--commit", default="")
    p.add_argument("--headline-key", default="")
    p.add_argument("--comment-id", default="")
    p.add_argument("--link", action="append", default=[])
    p.add_argument("--config", default=".claude/stack.json")
    return p.parse_args(argv)


def main(argv=None, env=None, sender=post, now=None, fetch=github_get):
    env = os.environ if env is None else env
    now = time.time() if now is None else now
    fail = 1 if env.get("NOTIFY_FAIL_ON_ERROR") == "1" else 0
    try:
        args = parse(argv)
    except ValueError:
        print("ERR:input args")
        return fail
    try:
        cfg = load_config(args.config)
    except ConfigError as error:
        print(f"ERR:config {error}")
        return fail
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,40}", args.item):
        print("ERR:input item")
        return fail
    if not cfg["enabled"] or not cfg["kinds"].get(gate(args)):
        print("notify skipped: disabled")
        return 0
    cfg["secrets"] = secret_values(cfg, env)
    try:
        html_text, plain_text = build(cfg, args), build(cfg, args, plain=True)
    except ValueError as error:
        print(f"ERR:input {error}")
        return fail
    mode = quiet_mode(cfg, args.kind, now)
    if mode == "skip":
        print("notify skipped: quiet hours")
        return 0
    marker = re.sub(r"[^A-Za-z0-9]", "", args.comment_id or args.commit)[:40] or "-"
    message = (html_text, plain_text, mode)
    if cfg["transport"] != "direct":
        # The workflow's run-name is `notify <key>`; GITHUB_REPOSITORY is what the run-name holds.
        key = f"{args.kind}:{env.get('GITHUB_REPOSITORY', '')}#{args.item}:{marker}"
        rows = run_rows(env, key, now, fetch)
        if rows is None:
            print("notify skipped: could not read runs")
            return 0
        # A skipped label run still succeeds and would use up perItemPerDay; needs-you is exempt ("already announced" stops repeats).
        per_item = args.kind != "needs-you"
        return send_once(cfg, args, env, sender, now, key, rows, message, fail, None, per_item)
    key = f"{args.kind}:{cfg['repo']}#{args.item}:{marker}"
    path = state_path(env)

    def record():
        write_state(path, [(k, t) for k, t in read_state(path, now) if now - t < 2 * 86400] + [(key, now)])

    if env.get("NOTIFY_DRY_RUN") == "1":
        return send_once(cfg, args, env, sender, now, key, read_state(path, now), message, fail, record)
    try:
        import fcntl  # Unix only; a dry run never needs it

        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        lock = os.open(path.with_suffix(".lock"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    except (OSError, ImportError, AttributeError) as exc:
        print(f"notify failed: {type(exc).__name__}")
        return fail
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)  # one check-send-record at a time
        return send_once(cfg, args, env, sender, now, key, read_state(path, now), message, fail, record)
    except OSError as exc:
        print(f"notify failed: {type(exc).__name__}")
        return fail
    finally:
        os.close(lock)


def send_once(cfg, args, env, sender, now, key, rows, message, fail, record, per_item=True):
    """The one dedupe, rate and send path for both transports. rows: (key, time) already sent."""
    html_text, plain_text, mode = message
    reason = limit_reason(cfg, args.kind, key, rows, now, per_item)
    if reason:
        print(f"notify skipped: {reason}")
        return 0
    if env.get("NOTIFY_DRY_RUN") == "1":
        print(html_text)
        return 0
    token, chat = env.get(cfg["tokenEnv"], ""), env.get(cfg["chatEnv"], "")
    if not token or not chat:
        print("notify skipped: no Telegram secrets")
        return 0
    try:
        status = deliver(sender, token, chat, html_text, plain_text, mode == "silent")
        error = None if status == 200 else f"HTTP {status}"
    except Exception as exc:  # print the class only: messages can hold the request
        error = type(exc).__name__
    if error:
        print(f"notify failed: {error}")
        return fail
    try:
        if record:  # direct only; for actions the successful run itself is the record
            record()
    except OSError:
        pass  # the message went out; report it as sent, not as a failure
    print("notify sent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
