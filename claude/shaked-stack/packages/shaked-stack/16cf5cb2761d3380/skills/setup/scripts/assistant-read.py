"""Read-only GitHub checks for a stack assistant: poll | status | notify | audit. Stdlib only, run with python3 -I.

Every call is a GET to api.github.com with no token; a redirect to another host is not followed. Prints
only these lines, never a title, body, model or session: WAKE <n>; running #<n> <branch>; queued <n>;
held <n>; stop yes|no; open-prs <n>; OWNER #<n> <url>; STALE #<n> <h>h; ERR:no-state; ERR:gh <path>; ERR:usage.
"""

import argparse
import datetime
import http.client
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"
PER_PAGE = 100
MAX_PAGES = 200  # 20,000 items; a list that long is not a board
REPO = re.compile(r"[A-Za-z0-9._-]+/[A-Za-z0-9._-]+")
BRANCH = re.compile(r"[A-Za-z0-9._/-]{1,80}")
LABEL = re.compile(r"[A-Za-z0-9._-]{1,50}")
STATE = re.compile(r"^<!-- board-state (\{.*\}) -->$", re.M)
PREFIX = "[dispatcher]"
UTC = datetime.timezone.utc


class Fail(Exception):
    """A call that did not give the expected JSON: printed as ERR:gh <path>."""

    def __init__(self, path):
        super().__init__(path)
        self.path = path


class SameHostOnly(urllib.request.HTTPRedirectHandler):
    """A redirect to another host is refused: the call fails instead of following it."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).hostname != "api.github.com":
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    """(status, body). GET only, no token. A non-2xx answer comes back as its status; a network error raises OSError."""
    request = urllib.request.Request(url, method="GET", headers={"Accept": "application/vnd.github+json", "User-Agent": "assistant-read"})
    try:
        with urllib.request.build_opener(SameHostOnly).open(request, timeout=20) as reply:
            return reply.status, reply.read()
    except urllib.error.HTTPError as error:
        return error.code, b""


def api(path, query=()):
    """One GET: the parsed JSON of a 200 answer, or Fail."""
    url = f"{API}/{path}" + ("?" + urllib.parse.urlencode(query) if query else "")
    try:
        status, body = fetch(url)
        data = json.loads(body) if status == 200 else None
    except (OSError, ValueError, http.client.HTTPException):
        data = None
    if data is None:
        raise Fail(path)
    return data


def pages(path, query=()):
    """Every item of a list endpoint, page by page to its last page."""
    items = []
    for page in range(1, MAX_PAGES + 1):
        data = api(path, [*query, ("per_page", PER_PAGE), ("page", page)])
        if not isinstance(data, list):
            raise Fail(path)
        items += [item for item in data if isinstance(item, dict)]
        if len(data) < PER_PAGE:
            return items
    raise Fail(path)


def now():
    return datetime.datetime.now(UTC)


def when(text):
    """An API timestamp (UTC, Z suffix) as a datetime, or None."""
    try:
        return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except (TypeError, ValueError):
        return None


def stamp(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def number_of(url):
    match = re.search(r"/(\d+)$", url) if isinstance(url, str) else None
    return int(match.group(1)) if match else None


def listed(state, key):
    value = state.get(key)
    return value if isinstance(value, list) else []


def poll(args):
    """WAKE <n> for comments made in the window, not on the board and not dispatcher comments; else nothing."""
    since = now() - datetime.timedelta(minutes=args.minutes)
    rows = pages(f"repos/{args.repo}/issues/comments", [("sort", "created"), ("direction", "asc"), ("since", stamp(since))])
    count = 0
    for row in rows:
        body = row.get("body") if isinstance(row.get("body"), str) else ""
        made = when(row.get("created_at"))
        if made and made >= since and number_of(row.get("issue_url")) != args.board and not body.lstrip().lower().startswith(PREFIX.lower()):
            count += 1
    if count:
        print(f"WAKE {count}")
    return 0


def status(args):
    """The board-state line of the board issue, read as poll.sh reads it."""
    issue = api(f"repos/{args.repo}/issues/{args.board}")
    body = issue.get("body") if isinstance(issue, dict) else None
    match = STATE.search(body.replace("\r", "")) if isinstance(body, str) else None
    try:
        state = json.loads(match.group(1)) if match else None
    except ValueError:
        state = None
    if not isinstance(state, dict):
        print("ERR:no-state")
        return 1
    out = []
    for row in listed(state, "running"):
        if isinstance(row, dict):
            number, branch = row.get("issue"), row.get("branch")
            shown = f"#{number}" if type(number) is int and number > 0 else "#?"
            name = branch if isinstance(branch, str) and BRANCH.fullmatch(branch) else "?"
            out.append(f"running {shown} {name}")
    prs = pages(f"repos/{args.repo}/pulls", [("state", "open")])
    out += [f"queued {len(listed(state, 'queued'))}", f"held {len(listed(state, 'held'))}",
            f"stop {'yes' if state.get('stop') is True else 'no'}", f"open-prs {len(prs)}"]
    print("\n".join(out))
    return 0


def notify(args):
    """OWNER lines for open issues and pull requests with the label, updated in the window."""
    since = now() - datetime.timedelta(hours=args.hours)
    out = []
    for item in pages(f"repos/{args.repo}/issues", [("state", "open"), ("labels", args.label), ("since", stamp(since))]):
        number, made = item.get("number"), when(item.get("updated_at"))
        if type(number) is int and made and made >= since:
            kind = "pull" if isinstance(item.get("pull_request"), dict) else "issues"
            out.append(f"OWNER #{number} https://github.com/{args.repo}/{kind}/{number}")
    if out:
        print("\n".join(out))
    return 0


def audit(args):
    """STALE lines for open pull requests with no update in the window."""
    current = now()
    cut = current - datetime.timedelta(hours=args.hours)
    out = []
    for pr in pages(f"repos/{args.repo}/pulls", [("state", "open"), ("sort", "updated"), ("direction", "asc")]):
        number, updated = pr.get("number"), when(pr.get("updated_at"))
        if type(number) is int and updated and updated < cut:
            out.append(f"STALE #{number} {int((current - updated).total_seconds() // 3600)}h")
    if out:
        print("\n".join(out))
    return 0


def valid(args):
    if not REPO.fullmatch(args.repo) or {".", ".."} & set(args.repo.split("/")):
        return False
    if getattr(args, "board", 1) < 1 or getattr(args, "minutes", 1) not in range(1, 1441) or getattr(args, "hours", 1) not in range(1, 8761):
        return False
    return not hasattr(args, "label") or bool(LABEL.fullmatch(args.label))


def usage(message):
    print("ERR:usage; see --help")  # argparse would echo the typed word
    raise SystemExit(2)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.error = usage
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in (("poll", poll), ("status", status), ("notify", notify), ("audit", audit)):
        s = sub.add_parser(name)
        s.error = usage
        s.add_argument("--repo", required=True, help="owner/name")
        if name in ("poll", "status"):
            s.add_argument("--board", type=int, required=True, help="board issue number")
        if name == "poll":
            s.add_argument("--minutes", type=int, default=35)
        if name == "notify":
            s.add_argument("--label", required=True)
            s.add_argument("--hours", type=int, default=24)
        if name == "audit":
            s.add_argument("--hours", type=int, default=168)
        s.set_defaults(fn=fn)
    try:
        args = p.parse_args(argv)
    except SystemExit as stop:  # usage has printed ERR:usage
        return stop.code
    if not valid(args):
        return usage("values")
    try:
        return args.fn(args)
    except Fail as failure:
        print(f"ERR:gh {failure.path}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
