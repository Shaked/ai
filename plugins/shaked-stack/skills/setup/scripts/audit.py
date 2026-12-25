"""Stack audit: `calls` lists the session reads, `report` prints the audit, `throughput` counts child sessions, merge time and review FAILs. Read-only: standard library, no network, no subprocess. Run with python3 -I."""

import datetime
import glob
import importlib.util
import json
import os
import re
import sys
import unicodedata

USAGE = (
    "usage: audit.py calls DIR [--days N | --hours N] [--self ID] [--pin ID]... [--max-sessions N] [--now ISO] [--transcript auto|PATH]\n"
    "       audit.py report DIR [--days N | --hours N] [--root DIR] [--public] [--questions] [--rows N] [--now ISO]\n"
    "                       [--self ID] [--transcript auto|PATH] [--baseline FILE]\n"
    "       audit.py throughput DIR [--days N | --hours N] [--now ISO] [--sessions FILE] [--prs FILE]\n"
)
MAX_FILE, MAX_FILES, MAX_TOTAL, MAX_ITEMS = 8 << 20, 600, 128 << 20, 1000
MAX_TEXT, MAX_STATEMENTS, PER_MESSAGE, CELL, ROWS = 20000, 5000, 50, 80, 12
MAX_SUMMARY = 200000  # a compaction summary is read whole: its owner-message list sits past MAX_TEXT
UTC = datetime.timezone.utc
REG, DIR = 0o100000, 0o040000
SID = re.compile(r"^session_[A-Za-z0-9]{1,64}$")
EID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
REPO = re.compile(r"^[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}$")
SESSION_FILE = re.compile(r"^sessions-[A-Za-z0-9_.-]{1,60}\.json$")
PAGE_FILE = re.compile(r"^([UBRAG])-(\d{1,3})\.json$")
USER_KINDS, RESULT_KINDS = ["user"], ["result", "control_request", "control_response", "other"]
EVENT_KINDS = {"user", "assistant", "result", "control_request", "control_response", "system", "other", "keep_alive",
               "stream_event", "tool_progress", "tool_use_summary", "rate_limit_event", "env_manager_log"}
SYSTEM_TAGS = ("<system-reminder>", "<command-", "<local-command", "<task-notification>", "<webhook-payload>", "<wake",
               "<child-session-event", "[Request interrupted")
OWNER_ORIGINS = {"user", "human", "owner", "typed", "web", "app", "cli", "mobile", "claude_ai"}
OTHER_ORIGINS = {"mcp_create_session", "mcp_send_message", "send_message", "scheduled", "schedule", "trigger", "webhook",
                 "task_notification", "task-notification", "peer", "hook", "system", "session_start", "cross_session"}
QUIET_TYPES = ("queued_notification", "mcp_auth_required", "autocompact_state", "prompt_suggestion", "control_cancel_request",
               "permission_response")  # real "other" types: none of them is a notice about a problem
CLOSERS = ("permission_response", "control_response", "control_cancel_request")  # each closes a can_use_tool request
DEEP_PAGES = 5  # event pages read for pinned and dispatcher sessions; a hand-started session reads 2
CONTINUED = "This session is being continued from a previous conversation"  # opens a compaction summary


def part(*parts):
    return "".join(parts)


# Secret and id shapes are built from parts, so the repository's own hygiene checks never match this source.
GENERIC = re.compile(r"[A-Za-z0-9+/_=-]{32,}")  # any long run of token characters
MCP_RUN = re.compile(r"\bmcp__[A-Za-z0-9_-]{1,80}(?![A-Za-z0-9_+/=@-]|\.\w)")  # an MCP tool name, mcp__<server>__<tool>, that ends at a
# non-token character; each part is checked on its own. Two parts of 31 characters or fewer joined by __ after mcp__ cannot be told
# from a tool name, so they stay visible.
PATTERNS = (
    re.compile(part("gh", r"[pousr]_[A-Za-z0-9]{10,}")),
    re.compile(part("github", r"_pat_\w{10,}")),
    re.compile(part(r"\bs", r"k-[A-Za-z0-9_-]{10,}")),
    re.compile(part(r"\b\d{8,10}:[A-Za-z0-9_-]{30,}")),
    re.compile(part("-", r"100\d{9,13}\b")),
    re.compile(part(r"\bchat[_ ]?id\W{1,3}-?\d{4,}"), re.I),
    re.compile(part("xo", r"x[bap]-[A-Za-z0-9-]+")),
    re.compile(part(r"\bAK", r"IA[0-9A-Z]{12,}")),
    re.compile(r"\beyJ[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}\.?[A-Za-z0-9_-]*"),
    re.compile(r"\bBearer\s+\S+", re.I),
    re.compile(r"(?<![A-Za-z0-9])(?:password|passwd|token|secret|api[_-]?key)\s*[=:]\s*\S+", re.I),
    re.compile(r"\b(?:session|env|toolu|msg)_[A-Za-z0-9]{3,}"),
    re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"),
    re.compile(r"[\w.+-]{1,64}@[\w-]{1,63}\.[\w.-]{1,63}"),
    re.compile(part("cl", r"aude-(?:\d|[a-z]+-\d)[\w.\[\]-]*"), re.I),
    re.compile(part("g", r"pt-\d[\w.-]*"), re.I),
    GENERIC,
)
QUERY = re.compile(r"(https?://[^\s?#`)\]]{1,300})\?\S*")
LABEL = r"#\d+|\b(?i:ticket|task|item|issue|pr|pull request)\s+\d+\b|\b[A-Z]{2,}-\d{2,}\b"
LABELS, BARE = re.compile(LABEL), re.compile("(?:" + LABEL + r")(?!\s*\()")
URL, TOKEN, SENT = re.compile(r"https?://([^/\s)]+)\S*"), re.compile(r"#n|\w+"), re.compile(r"(?<=[.!?])\s+")
STOP = set("""a an the and or but if then so to of in on at by for with from as is are was were be been being do does did have has
had will would can could should shall may might must it its this that these those i me my we our you your yourself he she they
them their there here not no yes just also very more most some any all each every than too only about into over after before
while when where which who whom what how why please always never again still""".split())
OWNER_ONLY = re.compile(
    r"\b(?:pay|payment|paid|billing|invoice|price|pricing|budget|spend|refund|charge|subscription|credit card|money)\b|\$\d"
    r"|\b(?:secret|password|credential|api key|token|log ?in|sign ?in|2fa)\b"
    r"|\b(?:delete|drop|wipe|purge|destroy|erase)\b[^\n]{0,80}\b(?:data|database|backups?|storage|production|prod|repo|repository|branch|table)\b"
    r"|\b(?:users? see|user-facing|customers? see|public (?:post|announcement)|what users)\b", re.I)
PERMISSION = re.compile(r"\b(?:approv\w*|allow\w*|permission\w*|prompt\w*|allowlist)\b", re.I)
APPROVALS = re.compile(r"^(?:yes|y|ok|okay|go|approve|approved|do it|go ahead|proceed|sure|yep)\W*$", re.I)
LOGIN = re.compile(r"\b(?:log ?in|sign ?in|oauth|credentials?|api key|token|secret|401)\b", re.I)
PROMPTING = re.compile(r"\b(?:approv\w*|permission\w*|allow\w*)\b", re.I)
RELAYED = re.compile(r"not (?:an )?approval|only the owner|can(?:not|'t) accept[^.]{0,60}(?:another|other) session"
                     r"|another (?:Claude )?session[^.]{0,80}\bapprov\w*|another (?:Claude )?session, not (?:from )?you", re.I)  # another session alone is a question
NETWORK = re.compile(r"network settings|allowlist|\bhosts?\b", re.I)  # an ask for a host on the allowlist, not a permission
RUNTIME = re.compile(r"request blocked|no rule allows|denied|\b403\b", re.I)
SUMMARY = re.compile(r"all user messages\s*:?", re.I)
CONSTANT = "!scheduled-task runs and Cowork sessions are not in the listing"
MAX_LINE, MAX_TRANSCRIPTS, MAX_TRANSCRIPT_BYTES = 8 << 20, 64, 1 << 30  # this session's transcript: per line, files, bytes
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
BASELINE_MAX, GONE = 30, "0 (gone)"
HARVEST = ("__list_events", "__get_session", "__list_sessions")  # the MCP calls whose results are read from the transcript
SPILLED = re.compile(r"saved to:? (/\S+\.(?:txt|json))")  # a result too large for the transcript, kept in a file
MAX_PENDING, LISTING_PAGES, FRESH = 10000, 10, datetime.timedelta(hours=1)
ENVELOPE, OBJECT = re.compile(r'\{\s*"ccr"'), re.compile(r'\{\s*"')
LISTING_SCOPE = json.dumps({"mine": True}, sort_keys=True)  # the scope of the audit's own listing, as its harvest key names it
FLOOR = datetime.datetime(1, 1, 1, tzinfo=UTC)
VERDICT = re.compile(r"^(?:VERDICT:\s*)?(FAIL|PASS)\b")  # a review verdict line in a PR comment
BUCKETS = (("0", 0, 0), ("1-2", 1, 2), ("3-4", 3, 4), ("5+", 5, None))  # child sessions running in one hour


# ---- text ----

def bump(notes, key, n=1):
    notes[key] = notes.get(key, 0) + n


def shapes(text):
    """The text with every secret and id shape redacted."""
    for pattern in PATTERNS:
        text = pattern.sub("[redacted]", text)
    return text


def pieces(text):
    """The text cut into plain runs and tool-name parts (split at the __ separators), so a name is checked part by part."""
    last = 0
    for match in MCP_RUN.finditer(text):
        yield text[last:match.start()]
        yield from match.group(0).split("__")
        last = match.end()
    yield text[last:]


def scrub(text):
    """Redact secret and id shapes. Invisible characters go first, so a token split by one still matches."""
    text = unicodedata.normalize("NFKC", str(text)[:MAX_TEXT])
    text = "".join(ch for ch in text if unicodedata.category(ch) not in ("Cf", "Cs", "Co", "Cn", "Zl", "Zp"))
    text = QUERY.sub(r"\1", text)
    for pattern in PATTERNS:  # the context patterns (a password=, a Bearer) read the whole line, tool names included
        if pattern is not GENERIC:
            text = pattern.sub("[redacted]", text)
    out, last = [], 0
    for match in MCP_RUN.finditer(text):
        out += [shapes(text[last:match.start()]), "__".join(shapes(part) for part in match.group(0).split("__"))]
        last = match.end()
    return "".join(out) + shapes(text[last:])


def secret_hit(text):
    """True when a line still has a secret or id shape: such a line is withheld."""
    whole = any(p.search(text) for p in PATTERNS if p is not GENERIC)
    return whole or any(p.search(part) for part in pieces(text) for p in PATTERNS)


def word(text, n):
    """A name from the data, as lower-case letters, digits, _ and - only: safe outside inline code."""
    return re.sub(r"[^a-z0-9_-]", "", str(text).lower())[:n] or "?"


def clean(text, n=CELL):
    """One line, no control, invisible or bidi characters and no backticks, cut to n characters."""
    out = []
    for ch in unicodedata.normalize("NFKC", str(text)[:MAX_TEXT]):
        if ch.isspace():
            out.append(" ")
        elif unicodedata.category(ch) not in ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp") and ch != "`":
            out.append(ch)
    return " ".join("".join(out).split())[:n]


def code(text, n=CELL):
    """A table cell: one line of inline code, so no link, mention, question or HTML renders or counts."""
    text = clean(scrub(text), 3 * MAX_TEXT)
    text = BARE.sub("…", LABELS.sub(lambda m: m.group(0) + " (quoted)", text)[:n])
    return "`" + (text.replace("|", "\\|") or "-") + "`"


def safe_line(line):
    return "[line withheld]" if secret_hit(line) else line


def emit(lines):
    if not lines:
        return
    data = ("\n".join(lines) + "\n").encode("utf-8", "replace")
    try:
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
    except AttributeError:
        sys.stdout.write(data.decode("utf-8"))


def parse_ts(value):
    if not isinstance(value, str) or not 0 < len(value) <= 64:
        return None
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    text = re.sub(r"(\.\d+)", lambda m: (m.group(1) + "000000")[:7], text, count=1)
    try:
        when = datetime.datetime.fromisoformat(text)
        return (when if when.tzinfo else when.replace(tzinfo=UTC)).astimezone(UTC)
    except (ValueError, OverflowError):
        return None


def day(when):
    return when.strftime("%Y-%m-%d")


def minute(when):
    return when.strftime("%Y-%m-%d %H:%M")


def get_in(node, *keys):
    for key in keys:
        node = node.get(key) if isinstance(node, dict) else None
    return node


# ---- files ----

def read_json(path, notes, budget):
    """Parsed JSON of a regular file, else (None, False) and a note. Never a link, FIFO or device; never a traceback."""
    if budget["files"] >= MAX_FILES or budget["bytes"] >= MAX_TOTAL:
        bump(notes, "files over the file or size cap")
        return None, False
    budget["files"] += 1
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(path, flags)
    except OSError:
        bump(notes, "files that could not be opened (missing, a link or no access)")
        return None, False
    try:
        info = os.fstat(fd)
        if info.st_mode & 0o170000 != REG:
            bump(notes, "files that are not regular files")
            return None, False
        if info.st_size > MAX_FILE:
            bump(notes, "files over 8 MiB")
            return None, False
        data, left = [], MAX_FILE + 1
        while left > 0:
            block = os.read(fd, min(1 << 20, left))
            if not block:
                break
            data.append(block)
            left -= len(block)
    except OSError:
        bump(notes, "files that could not be read")
        return None, False
    finally:
        os.close(fd)
    data = b"".join(data)
    budget["bytes"] += len(data)
    try:
        return json.loads(data.decode("utf-8-sig")), True
    except (ValueError, RecursionError, MemoryError):
        bump(notes, "files that are not valid JSON or are nested too deep")
        return None, False


def listing(path):
    try:
        return sorted(os.listdir(path))
    except OSError:
        return []


def is_dir(path):
    try:
        return os.lstat(path).st_mode & 0o170000 == DIR
    except OSError:
        return False


def page_items(doc):
    node = doc.get("ccr") if isinstance(doc, dict) and isinstance(doc.get("ccr"), dict) else doc
    if isinstance(node, dict) and isinstance(node.get("data"), list):
        return node["data"][:MAX_ITEMS], node.get("has_more") is True
    if isinstance(node, dict) and "data" not in node and ("has_more" in node or "first_id" in node):  # an empty page leaves data out
        return [], node.get("has_more") is True
    if isinstance(node, dict) and isinstance(node.get("event"), dict):
        return [node["event"]], False
    if isinstance(node, dict) and "created_at" in node:
        return [node], False
    if isinstance(node, list):
        return node[:MAX_ITEMS], False
    return None


def session_row(raw):
    node = raw.get("ccr") if isinstance(raw.get("ccr"), dict) else raw
    sid = node.get("id")
    if not (isinstance(sid, str) and SID.match(sid)):
        return None
    summary = node.get("post_turn_summary")
    needs = summary.get("needs_action") if isinstance(summary, dict) else node.get("needs_action")
    parent = node.get("parent_session_id")
    boundary = get_in(node, "external_metadata", "context_usage", "after_boundary")
    return {
        "id": sid, "title": node.get("title") if isinstance(node.get("title"), str) else "",
        "parent": parent if isinstance(parent, str) and parent else ("?" if parent else None),
        "bucket": str(node.get("status_bucket") or "").lower().replace("session_status_bucket_", ""),
        "status": str(node.get("session_status") or "").lower().replace("session_status_", ""),
        "conn": str(node.get("connection_status") or "").lower(),
        "needs": needs if isinstance(needs, str) else ("needs action" if needs is True else ""),
        "when": parse_ts(node.get("updated_at")) or parse_ts(node.get("created_at")),
        "boundary": boundary if isinstance(boundary, str) and EID.match(boundary) else None,
    }


def add_row(rows, row):
    """One row per session: the one updated last."""
    old = rows.get(row["id"])
    if old is None or (row["when"] and (not old["when"] or row["when"] > old["when"])):
        rows[row["id"]] = row


def g_boundary(doc):
    """The compaction boundary of a get_session result (None when the session never compacted)."""
    boundary = get_in(doc, "ccr", "external_metadata", "context_usage", "after_boundary")
    boundary = boundary or get_in(doc, "external_metadata", "context_usage", "after_boundary")
    return boundary if isinstance(boundary, str) and EID.match(boundary) else None


def load(path, notes, now):
    """Sessions and event pages saved under path: (rows, pages) with pages[id][series] = [(page, items, more)]. A row or a get_session
    read dated after now is not seen, so it is left out."""
    budget, rows, pages = {"files": 0, "bytes": 0}, {}, {}
    for name in listing(path):
        if not SESSION_FILE.match(name):
            continue
        doc, ok = read_json(os.path.join(path, name), notes, budget)
        got = page_items(doc) if ok else None
        if ok and got is None:
            bump(notes, "files with an unknown shape")
        for raw in got[0] if got else []:
            row = session_row(raw) if isinstance(raw, dict) else None
            if row is None:
                bump(notes, "session rows without a valid id")
            elif seen_at(row["when"], now):
                add_row(rows, row)
    base = os.path.join(path, "events")
    for sid in listing(base) if is_dir(base) else []:
        folder = os.path.join(base, sid)
        if not SID.match(sid) or not is_dir(folder):
            bump(notes, "entries in the events folder that are not a session folder")
            continue
        for name in listing(folder):
            found = PAGE_FILE.match(name)
            doc, ok = read_json(os.path.join(folder, name), notes, budget) if found else (None, False)
            if not ok:
                continue
            series, number = found.group(1), int(found.group(2))
            if series == "G":  # get_session: the boundary (None when the session never compacted), and the row if the listing lacks it
                row = session_row(doc) if isinstance(doc, dict) else None
                if row and row["id"] == sid and not seen_at(row["when"], now):
                    continue
                pages.setdefault(sid, {}).setdefault("G", []).append((number, [], False, g_boundary(doc)))
                if row and row["id"] == sid and sid not in rows:
                    rows[sid] = row
                continue
            got = page_items(doc)
            if got is None:
                bump(notes, "files with an unknown shape")
            else:
                pages.setdefault(sid, {}).setdefault(series, []).append((number, got[0], got[1], None))
    return rows, pages


# ---- events ----

def event(item, notes):
    """(kind, time, uuid, fields): the kind's own fields with internal_anthropic_catchall merged in, or None."""
    if not isinstance(item, dict):
        bump(notes, "events that are not objects")
        return None
    when = parse_ts(item.get("created_at"))
    kinds = [k for k, v in item.items() if k != "created_at" and isinstance(v, dict)]
    if when is None or len(kinds) != 1:
        bump(notes, "events with an unknown shape")
        return None
    kind = kinds[0]
    if kind == "internal_anthropic_catchall":  # a bare "other" event: its fields are the catchall, and it has no uuid
        kind, own = "other", item[kind]
    else:
        own = item[kind]
    fields = dict(own)
    inner = fields.get("internal_anthropic_catchall")
    if isinstance(inner, dict):
        fields.update(inner)
    if kind not in EVENT_KINDS:
        bump(notes, "events of an unknown kind (" + word(kind, 20) + ")")
        return None
    uuid = own.get("uuid")
    return kind, when, uuid if isinstance(uuid, str) else None, fields


def contents(fields, limit=MAX_TEXT):
    """(text, tool uses, has a tool result) of an event's message, the text cut to limit characters."""
    message = fields.get("message")
    body = message.get("content") if isinstance(message, dict) else fields.get("content")
    texts, uses, result = [], [], False
    if isinstance(body, str):
        texts.append(body[:limit])
    elif isinstance(body, list):
        for piece in body[:200]:
            kind = piece.get("type") if isinstance(piece, dict) else None
            if kind == "text" and isinstance(piece.get("text"), str):
                texts.append(piece["text"][:limit])
            elif kind == "tool_use":
                uses.append(piece)
            elif kind == "tool_result":
                result = True
    return "\n".join(texts)[:limit], uses, result


def notice(fields):
    return " ".join(fields[k][:MAX_TEXT] for k in ("text", "message", "error", "reason", "notice", "detail", "result", "subtype")
                    if isinstance(fields.get(k), str))[:MAX_TEXT]


def origin(fields):
    for key in ("inbound_origin", "origin"):
        if key in fields:
            node = fields[key]
            node = node.get("kind") if isinstance(node, dict) else node
            return clean(node, 40).lower() if isinstance(node, str) else "?"
    return None


def owner_text(ev, notes):
    """The owner's typed text of a user event, else None. Unknown origins are not counted and are named."""
    kind, _, _, fields = ev
    text, _, result = contents(fields)
    if kind != "user" or result or not text.strip():
        return None
    if any(fields.get(k) for k in ("isSynthetic", "isMeta", "isCompactSummary", "agent_id", "parent_tool_use_id")):
        return None
    if fields.get("text_not_typed") is True or text.lstrip().startswith(SYSTEM_TAGS):
        return None
    kind_of = origin(fields)
    if kind_of in OTHER_ORIGINS:
        return None
    if kind_of is not None and kind_of not in OWNER_ORIGINS:
        bump(notes, "messages of an unknown origin (" + word(kind_of, 30) + ")")
        return None
    return text


def summary_list(text):
    found, out = SUMMARY.search(text), []
    for line in text[found.end():].splitlines() if found else []:
        line = line.strip()
        item = re.match(r"(?:[-*•]|\d+[.)])\s+(.*)", line)
        if item:
            out.append(item.group(1).strip().strip("\"“”'")[:MAX_TEXT])
        elif out:
            break
    return out[:200]


def statements(text):
    out = []
    for line in text[:MAX_TEXT].splitlines():
        for piece in SENT.split(line):
            norm = unicodedata.normalize("NFKC", piece).lower()
            words = TOKEN.findall(re.sub(r"#\d+", "#n", URL.sub(r"\1", norm)))
            words = frozenset(sorted(w for w in words if w not in STOP)[:60])  # bounded, so clustering stays fast
            if len(words) >= 4:
                out.append((piece.strip(), words))
    return out[:PER_MESSAGE]


def jaccard(a, b):
    return len(a & b) / len(a | b)


def cluster(items):
    """Greedy clusters of (time, message, session, text, words); a statement joins the first cluster it matches at 0.5."""
    groups, index = [], {}
    for when, msg, sid, text, words in items:
        near = {}
        for w in words:
            for g in index.get(w, ()):
                near[g] = near.get(g, 0) + 1
        hit = next((g for g in sorted(near) if near[g] / (len(words) + len(groups[g]["words"]) - near[g]) >= 0.5), None)
        if hit is None:
            hit = len(groups)
            groups.append({"words": words, "texts": [], "msgs": set(), "sessions": set(), "last": when, "count": {}})
            for w in words:
                index.setdefault(w, []).append(hit)
        g = groups[hit]
        g["texts"].append(text)
        g["msgs"].add(msg)
        g["sessions"].add(sid)
        g["last"] = max(g["last"], when)
        for w in words:
            g["count"][w] = g["count"].get(w, 0) + 1
    return [g for g in groups if len(g["msgs"]) >= 2]


def fix_class(texts):
    joined = " ".join(t[:300] for t in texts[:5])  # bounded, so a hostile line cannot make the pattern slow
    return "owner-only" if OWNER_ONLY.search(joined) else "permission" if PERMISSION.search(joined) else "todo"


def tool_text(tool, data):
    """Tool name and the first 60 characters of its command (or first text input)."""
    name = tool if isinstance(tool, str) else "?"
    if isinstance(data, dict):
        cmd = data.get("command")
        cmd = cmd if isinstance(cmd, str) else next((v for v in data.values() if isinstance(v, str)), "")
        return clean(scrub(name), 40), clean(scrub(cmd), 60)
    return clean(scrub(name), 40), ""


def request(fields):
    """(request id, tool, input) of a can_use_tool control request, else None."""
    req = fields.get("request") if isinstance(fields.get("request"), dict) else fields
    if req.get("subtype", fields.get("subtype")) != "can_use_tool":
        return None
    rid = fields.get("request_id") or req.get("request_id")
    return rid if isinstance(rid, str) else None, req.get("tool_name"), req.get("input")


def answered(fields):
    inner = fields.get("response") if isinstance(fields.get("response"), dict) else {}
    rid = fields.get("request_id") or inner.get("request_id")
    return rid if isinstance(rid, str) else None


def blocked_class(row, evs):
    """(class, tool, detail) of a stalled session. The first match in the SPEC's order wins."""
    asked, replied, results, notices, spoken, uses = {}, set(), [], [], [], []
    for kind, _, uuid, fields in evs:
        text, tools, _ = contents(fields)
        if kind == "control_request" and request(fields):
            rid, tool, data = request(fields)
            asked[rid or uuid or str(len(asked))] = (tool, data)
        elif kind == "control_response" or fields.get("type") in CLOSERS:
            replied.add(answered(fields))
        elif kind == "result":
            results.append(fields)
            spoken.append(fields["result"][:MAX_TEXT] if isinstance(fields.get("result"), str) else "")
        elif kind in ("other", "system"):
            if fields.get("type") not in QUIET_TYPES:
                notices.append(notice(fields))
        elif kind == "assistant":
            uses += tools
            spoken.append(text)
    names = [u.get("name") for u in uses if isinstance(u.get("name"), str)]
    reported = " ".join(notices)
    latest = results[-1] if results else {}  # an older result was already answered: only the latest one counts
    results_text = latest["result"][:MAX_TEXT] if isinstance(latest.get("result"), str) else ""
    seen = " ".join([row["needs"], results_text, reported])
    if any("request_credential" in n for n in names) or LOGIN.search(" ".join([row["needs"], reported])):  # never result prose
        return "login or secret", "", ""
    open_requests = [v for k, v in asked.items() if k not in replied]
    if not open_requests and NETWORK.search(row["needs"]):  # before the permission class, but an open request is a prompt first
        return "network", "", ""
    if open_requests or PROMPTING.search(row["needs"]):
        return ("permission prompt",) + (tool_text(*open_requests[0]) if open_requests else ("", row["needs"]))
    if RELAYED.search(" ".join(spoken)):
        return "refused relayed approval", "", ""
    denial = latest.get("permission_denials")
    if isinstance(denial, list) and denial and isinstance(denial[0], dict):
        return ("runtime refusal",) + tool_text(denial[0].get("tool_name"), denial[0].get("tool_input"))
    found = RUNTIME.search(seen)
    if found:
        return "runtime refusal", "", seen[max(found.start() - 20, 0):][:60]
    last = [x for x in (spoken[-1] if spoken else "").strip().splitlines() if x.strip()][-1:]
    if any(n == "AskUserQuestion" for n in names) or "## Blocked on you" in " ".join(spoken) \
            or (last and (last[0].startswith("BLOCKED") or last[0].rstrip().endswith("?"))):
        return "owner question", "", ""
    open_need = bool(row["needs"]) and row["bucket"] != "completed" and row["status"] != "archived"  # as in stalled()
    return ("owner question", "", "") if open_need else ("other", "", row["bucket"])  # an open need is the owner's


def stalled(row):
    """Blocked, failed or disconnected, or with an open need. A need on a completed or archived session is stale."""
    open_need = bool(row["needs"]) and row["bucket"] != "completed" and row["status"] != "archived"
    return row["bucket"] in ("blocked", "failed") or row["conn"] == "disconnected" or open_need


def permission_module(notes):
    """The permissions member's hook module, loaded by path (checkout or cache layout beside this plugin), else None."""
    here = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
    top, found = os.path.dirname(here), []
    tail = os.path.join("skills", "permissions", "scripts", "permissions.py")
    found += [os.path.join(top, "permissions", tail)]
    cached = glob.glob(os.path.join(glob.escape(os.path.dirname(top)), "permissions", "*", tail))
    found += sorted(cached, key=lambda path: ([int(n) for n in re.findall(r"\d+", path.split(os.sep)[-5])], path), reverse=True)
    for path in found:
        if os.path.isfile(path):
            sys.dont_write_bytecode = True  # importing must not write a cache file
            try:
                spec = importlib.util.spec_from_file_location("stack_audit_permissions", path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                return module if callable(getattr(module, "decide", None)) else None
            except Exception:
                break
    bump(notes, "!the permissions member was not found: the Hook allows column says unknown")
    return None


def config_of(doc):
    """The same shape check as the permissions hook's own config loader: anything else allows nothing."""
    ok = isinstance(doc, dict) and isinstance(doc.get("commands", []), list)
    return doc if ok else None


# ---- this session's transcript ----

def transcript_paths(spec, notes):
    """[(path, main)] of this session: auto finds its main file and its subagent files under HOME, each resolved under the real
    path of the projects folder (a link out of it is refused); a PATH counts only when its name is the session's own. Only the
    main file feeds this session's events."""
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    if not UUID.fullmatch(sid):
        return []
    if spec != "auto":
        return [(spec, True)] if os.path.basename(spec) == sid + ".jsonl" else []
    base = os.path.join(os.path.expanduser("~"), ".claude", "projects")
    real = os.path.realpath(base)
    main = sorted(glob.glob(os.path.join(glob.escape(base), "*", sid + ".jsonl")))
    subs = sorted(glob.glob(os.path.join(glob.escape(base), "*", sid, "subagents", "agent-*.jsonl")))
    kept = []
    for path, is_main in [(p, True) for p in main] + [(p, False) for p in subs]:
        resolved, rel = os.path.realpath(path), os.path.relpath(path, base)  # kept only when no part below the folder is a link
        if resolved == os.path.join(real, rel):
            kept.append((resolved, is_main))
        else:
            bump(notes, "transcript files behind a link or outside the projects folder (not read)")
    return kept


def series_of(kinds, after):
    """The series of a list_events call by its kinds and cursor: U (user), B (user after a boundary), R (results), A (assistant)."""
    if kinds == ("user",):
        return "B" if after else "U"
    if kinds == tuple(sorted(RESULT_KINDS)):
        return "R"
    return "A" if kinds == ("assistant",) else None


def page_edges(node, items, ident):
    """(first, last) ids of a page: as the envelope names them, else the ids of its first and last items."""
    first, last = node.get("first_id"), node.get("last_id")
    if not isinstance(first, str) and items:
        first = ident(items[0])
    if not isinstance(last, str) and items:
        last = ident(items[-1])
    return (first if isinstance(first, str) else None), (last if isinstance(last, str) else None)


def ident_of(tool, raw):
    """The id of one listed row (list_sessions) or one event (list_events), or None."""
    if tool == "list_sessions":
        row = session_row(raw) if isinstance(raw, dict) else None
        return row["id"] if row else None
    found = event(raw, {}) if isinstance(raw, dict) else None
    return found[2] if found else None


def envelope_of(text):
    """The JSON object at the first {"ccr" (else the first {"; pretty-printed JSON has whitespace after its brace), or None."""
    at = ENVELOPE.search(text) or OBJECT.search(text)
    if at is None:
        return None
    try:
        doc = json.JSONDecoder().raw_decode(text, at.start())[0]
    except (ValueError, RecursionError):
        return None
    return doc if isinstance(doc, dict) else None


class Harvest:
    """The results of this session's own list_events, get_session and list_sessions calls, paired with their calls by id. The newest
    result of a key (tool, session, kinds, before_id, after_id) wins. A spilled result is read only from this session's tool-results."""

    def __init__(self, sid, notes):
        self.sid, self.notes = sid, notes
        self.projects = os.path.realpath(os.path.join(os.path.expanduser("~"), ".claude", "projects"))
        self.pending, self.best, self.seq = {}, {}, 0

    def feed(self, item):
        """Pair the calls and results of one transcript line with their ids."""
        body = get_in(item, "message", "content")
        when = parse_ts(item.get("timestamp"))
        for part in body[:200] if isinstance(body, list) else []:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "tool_use":
                name, uid = part.get("name"), part.get("id")
                if isinstance(name, str) and isinstance(uid, str) and name.startswith("mcp__") and name.endswith(HARVEST) \
                        and len(self.pending) < MAX_PENDING:
                    self.pending[uid] = (name, part.get("input"), when)
            elif part.get("type") == "tool_result":
                uid = part.get("tool_use_id")
                if isinstance(uid, str) and uid in self.pending:
                    name, args, asked = self.pending.pop(uid)
                    self.store(name, args, when or asked, part.get("content"))

    def store(self, name, args, when, content):
        if not isinstance(args, dict):
            return
        tool = name[name.rfind("__") + 2:]
        sid = args.get("session_id") if isinstance(args.get("session_id"), str) else None
        kinds = args.get("kinds")
        kinds = tuple(sorted(k for k in kinds if isinstance(k, str))) if isinstance(kinds, list) else ()
        before = args.get("before_id") if isinstance(args.get("before_id"), str) else None
        after = args.get("after_id") if isinstance(args.get("after_id"), str) else None
        if tool == "list_sessions":  # a listing's scope (mine, children, filters) is part of its key; only paging args are not
            sid = json.dumps({k: v for k, v in args.items() if k not in ("limit", "after_id", "before_id")}, sort_keys=True)[:2000]
        if sid is None:
            return
        key = (tool, sid, kinds, before, after)
        self.seq += 1
        order = (when or FLOOR, self.seq)
        if key in self.best and self.best[key][0] > order:
            return
        doc = self.decode(content)
        if doc is None:
            bump(self.notes, "harvested results that are not JSON or are not read")
            return
        got = {"when": when, "items": [], "more": False, "first": None, "last": None, "boundary": None, "row": None}
        if tool == "get_session":
            got["boundary"], got["row"] = g_boundary(doc), session_row(doc)
        else:
            paged = page_items(doc)
            if paged is None:
                bump(self.notes, "harvested results with an unknown shape")
                return
            got["items"], got["more"] = paged
            node = doc.get("ccr") if isinstance(doc.get("ccr"), dict) else doc
            got["first"], got["last"] = page_edges(node, got["items"], lambda raw: ident_of(tool, raw))
        self.best[key] = (order, got)

    def decode(self, content):
        """The JSON envelope of a result: inline first. Only when the inline text holds none, and the text before its first brace names
        a spilled file, is that file read: a JSON array of text blocks, or a bare envelope."""
        if isinstance(content, list):
            text = "\n".join(p["text"] for p in content if isinstance(p, dict) and isinstance(p.get("text"), str))
        else:
            text = content if isinstance(content, str) else ""
        doc = envelope_of(text)
        if doc is not None:
            return doc
        brace = text.find("{")
        found = SPILLED.search(text, 0, brace if brace >= 0 else len(text))
        if not found:
            return None
        body = self.spilled(found.group(1))
        if body is None:
            return None
        try:
            blocks = json.loads(body)
        except (ValueError, RecursionError):
            blocks = None
        if isinstance(blocks, list):  # Claude Code keeps a too-large result as [{"type": "text", "text": ...}]
            body = "\n".join(b["text"] for b in blocks if isinstance(b, dict) and isinstance(b.get("text"), str))
        return envelope_of(body)

    def spilled(self, path):
        """The text of a spilled result, when its real path is a regular file of up to 8 MiB inside this session's tool-results."""
        real = os.path.realpath(path)
        try:
            parts = os.path.relpath(real, self.projects).split(os.sep)
        except ValueError:
            parts = [os.pardir]
        if parts[0] == os.pardir or len(parts) < 4 or parts[1] != self.sid or parts[2] != "tool-results":
            bump(self.notes, "spilled results outside this session's tool-results (not read)")
            return None
        try:
            fd = os.open(real, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0))
        except OSError:
            bump(self.notes, "spilled results that could not be opened (not read)")
            return None
        try:
            info = os.fstat(fd)
            if info.st_mode & 0o170000 != REG or info.st_size > MAX_FILE:
                bump(self.notes, "spilled results that are not regular files of 8 MiB or less (not read)")
                return None
            data, size = [], 0
            while size <= MAX_FILE:
                block = os.read(fd, 1 << 20)
                if not block:
                    break
                data.append(block)
                size += len(block)
        except OSError:
            bump(self.notes, "spilled results that could not be read (not read)")
            return None
        finally:
            os.close(fd)
        return b"".join(data)[:MAX_FILE].decode("utf-8", "replace")

    def lookup(self, tool, sid=None, kinds=(), before=None, after=None):
        """The newest harvested result of one call's key, or None."""
        hit = self.best.get((tool, sid, tuple(sorted(kinds)), before, after))
        return hit[1] if hit else None


def transcript_lines(fd, notes, budget):
    """Whole lines of an open file, streamed in 1 MiB blocks. A line over 8 MiB is skipped and counted; the reading goes on."""
    carry, skipping = b"", False
    while True:
        block = os.read(fd, 1 << 20)
        if not block:
            break
        budget["bytes"] += len(block)
        if budget["bytes"] > MAX_TRANSCRIPT_BYTES:
            bump(notes, "transcript bytes over the 1 GiB cap")
            carry = b""
            break
        while block:
            cut = block.find(b"\n")
            piece, block = (block, b"") if cut < 0 else (block[:cut], block[cut + 1:])
            if skipping:
                skipping = cut < 0
                continue
            carry += piece
            if len(carry) > MAX_LINE:
                bump(notes, "transcript lines over 8 MiB (skipped)")
                carry, skipping = b"", cut < 0
            elif cut >= 0:
                yield carry
                carry = b""
    if carry:
        yield carry


def own_line(raw, start, now, notes, seen, events, harvest=None):
    """A line's timestamp (None when it has none, is not JSON or is after now). A user line in the window that is not a side chain is an
    event, once per uuid. A line dated after now is not read as an event. Every line goes to the harvest, which pairs this session's
    calls with their results, so a call logged after now is not asked again; what the harvest holds is bounded where it is read."""
    if not raw.strip():
        return None
    try:
        item = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        bump(notes, "transcript lines that are not valid JSON")
        return None
    if not isinstance(item, dict):
        bump(notes, "transcript lines that are not valid JSON")
        return None
    when = parse_ts(item.get("timestamp"))
    if harvest is not None:  # every line feeds the harvest: a call logged after now is answered, so a rerun of calls does not ask again
        harvest.feed(item)
    if when is None or when > now:
        return None
    if item.get("type") == "user" and not item.get("isSidechain") and start <= when <= now:
        uid = item.get("uuid") if isinstance(item.get("uuid"), str) else None
        if uid is not None:
            if uid in seen:
                return when
            seen.add(uid)
        keys = {"message": item.get("message"), "isSynthetic": item.get("isSynthetic"), "isMeta": item.get("isMeta"),
                "isCompactSummary": item.get("isCompactSummary"), "origin": item.get("origin"), "agent_id": item.get("agentId")}
        fields = {k: v for k, v in keys.items() if v is not None}  # an absent field is absent, not a null origin
        events.append(("user", when, uid, fields))
    return when


def own_transcript(spec, start, now, notes):
    """(found, events, first, files, harvest) of this session's transcript. events: its user lines in the window; first: the earliest
    timestamp read; harvest: the results of its list calls. A file that is not regular, is older than the window or is over a cap is not read."""
    budget, found, events, seen, first, files = {"bytes": 0}, False, [], set(), None, 0
    harvest = Harvest(os.environ.get("CLAUDE_CODE_SESSION_ID", ""), notes)
    for number, (path, main) in enumerate(transcript_paths(spec, notes)):
        if number >= MAX_TRANSCRIPTS:
            bump(notes, "transcript files over the 64 file cap")
            break
        try:
            fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0))
        except OSError:
            bump(notes, "transcript files that could not be opened")
            continue
        try:
            info = os.fstat(fd)
            if info.st_mode & 0o170000 != REG:
                bump(notes, "transcript files that are not regular files")
            elif info.st_nlink > 1:  # a hard link can name another session's transcript
                bump(notes, "transcript files that are hard links (not read)")
            elif info.st_mtime >= start.timestamp():
                found, files = found or main, files + 1
                sink, dedupe = (events, seen) if main else ([], set())  # a subagent file is read for its lines, never for events
                for raw in transcript_lines(fd, notes, budget):
                    when = own_line(raw, start, now, notes, dedupe, sink, harvest)
                    if main and when is not None and (first is None or when < first):
                        first = when
        except OSError:
            bump(notes, "transcript files that could not be read")
        finally:
            os.close(fd)
    return found, events, first, files, harvest


# ---- arguments ----

def parse_args(words, flags, values, multi=()):
    """Hand-parsed, so no typed word is ever echoed. (dir, options) or None."""
    opts, rest, i = {}, [], 0
    while i < len(words):
        name, eq, value = words[i].partition("=")
        i += 1
        if words[i - 1] == "--":
            rest += words[i:]
            break
        if name in flags and not eq:
            opts[name] = True
        elif name in values or name in multi:
            if not eq:
                value, i = (words[i] if i < len(words) else None), i + 1
            if value is None or (name in opts and name not in multi):
                return None
            if name in multi:
                opts.setdefault(name, []).append(value)
            else:
                opts[name] = value
        elif name.startswith("-") and name != "-":
            return None
        else:
            rest.append(words[i - 1])
    return (rest[0], opts) if len(rest) == 1 else None


def number(text, low, high):
    return int(text) if isinstance(text, str) and re.fullmatch(r"\d{1,6}", text) and low <= int(text) <= high else None


def window(opts):
    """(now, start) or None."""
    now = parse_ts(opts["--now"]) if "--now" in opts else datetime.datetime.now(UTC)
    if now is None or ("--days" in opts and "--hours" in opts):
        return None
    if "--hours" in opts:
        count = number(opts["--hours"], 1, 87600)
        span = datetime.timedelta(hours=count or 0)
    else:
        count = number(opts.get("--days", "3"), 1, 3650)
        span = datetime.timedelta(days=count or 0)
    return (now, now - span) if count else None


# ---- calls ----

def pinned_row(sid):
    """The row of a pinned session, or of this session when the listing does not hold it."""
    return {"id": sid, "title": "pinned session", "parent": None, "bucket": "", "status": "", "conn": "", "needs": "", "when": None, "boundary": None}


def plan(rows, start, selves, cap, hide=frozenset()):
    """[(why, row, series)]: what to read and how, newest session first. The rest are counted as skipped. A hidden session is not read."""
    kids = {r["parent"] for r in rows.values() if r["parent"]}
    inside = sorted((r for r in rows.values() if r["when"] is None or r["when"] >= start), key=lambda r: (r["when"] or start, r["id"]), reverse=True)
    pinned = [rows.get(s) or pinned_row(s) for s in selves if s not in hide]
    out = []
    for r in inside:
        if r["id"] in selves:
            continue
        if r["id"] in kids:
            out.append(("dispatcher", r))
        elif r["parent"]:
            if stalled(r):
                out.append(("failed" if r["bucket"] == "failed" else "blocked", r))
        else:
            out.append(("hand-started", r))
    keep = out[:max(cap - len(pinned), 0)]
    order = {"dispatcher": 1, "blocked": 2, "failed": 3, "hand-started": 4}
    first = [("pinned", r) for r in pinned] + sorted(keep, key=lambda t: order[t[0]])
    return first, len(out) - len(keep)


def harvest_rows(harvest, rows, notes, now):
    """The rows of the listings and the get_session rows harvested from the transcript, one per session. A row dated after now is
    not seen."""
    for (tool, sid, _, _, _), (_, got) in (harvest.best.items() if harvest else ()):
        if tool == "list_sessions":
            for raw in got["items"]:
                row = session_row(raw) if isinstance(raw, dict) else None
                if row is None:
                    bump(notes, "session rows without a valid id")
                elif seen_at(row["when"], now):
                    add_row(rows, row)
        elif tool == "get_session" and got["row"] and got["row"]["id"] == sid and sid not in rows and seen_at(got["row"]["when"], now):
            rows[sid] = got["row"]


def harvest_pages(harvest, pages, notes):
    """The event pages and get_session boundaries harvested from the transcript, in the shape load gives saved pages. Each series
    is chained from its first page by before_id = first_id; a page off the chain is counted under Not read."""
    groups = {}
    for (tool, sid, kinds, before, after), (_, got) in (harvest.best.items() if harvest else ()):
        if tool == "get_session":
            pages.setdefault(sid, {}).setdefault("G", []).append((1, [], False, got["boundary"]))
        elif tool == "list_events" and series_of(kinds, after):
            series = series_of(kinds, after)
            groups.setdefault((sid, series), {})[after if series == "B" else before] = got
    for (sid, series), group in groups.items():
        out = pages.setdefault(sid, {}).setdefault(series, [])
        if series == "B":
            out += [(n, got["items"], got["more"], None) for n, got in enumerate(group.values(), 1)]
            continue
        cur, n, seen, base = group.get(None), 0, set(), max((p[0] for p in out), default=0)
        while cur is not None and id(cur) not in seen:
            seen.add(id(cur))
            n += 1
            out.append((base + n, cur["items"], cur["more"], None))
            cur = group.get(cur["first"]) if cur["first"] else None
        if len(seen) < len(group):
            bump(notes, "harvested event pages not on a page chain", len(group) - len(seen))


def oldest(items):
    """The earliest event time of a page, or None."""
    times = []
    for raw in items:
        found = event(raw, {}) if isinstance(raw, dict) else None
        if found:
            times.append(found[1])
    return min(times) if times else None


def row_time(raw):
    row = session_row(raw) if isinstance(raw, dict) else None
    return row["when"] if row else None


def seen_at(when, now):
    """Whether a row, line or read dated when is seen by a replay at now: one dated after now is not. One with no date is."""
    return when is None or when <= now


def dated_after(item, now):
    """Whether a listed event is dated after now. Such an event is skipped before event() reads it, so no note counts it."""
    when = parse_ts(item.get("created_at")) if isinstance(item, dict) else None
    return when is not None and when > now


def fresh(got, updated):
    """A harvested result counts when it is later than the row's last update; a row with no update time takes any result."""
    if got is None:
        return False
    return updated is None or (got["when"] is not None and got["when"] > updated)


def listing_calls(harvest, now, start):
    """The list_sessions calls still to make: page 1 unless one was harvested within an hour of now; then the next page while the
    last one has more and at least one row was updated in the window, 10 pages at most."""
    base = {"mine": True, "limit": 100}
    head = harvest.lookup("list_sessions", LISTING_SCOPE) if harvest else None
    if head is None or head["when"] is None or head["when"] < now - FRESH:
        return [base]
    cur, n = head, 1
    while cur["more"] and n < LISTING_PAGES and any((row_time(raw) or FLOOR) >= start for raw in cur["items"]):
        if cur["last"] is None:
            return []
        nxt = harvest.lookup("list_sessions", LISTING_SCOPE, after=cur["last"])
        if nxt is None:
            return [dict(base, after_id=cur["last"])]
        cur, n = nxt, n + 1
    return []


def event_walk(harvest, sid, kinds, updated, cap, limit, start):
    """The args of the next list_events call of one series, or None when it is done: page 1 while it is not fresh; then page k+1
    while page k has more, its oldest event is in the window, and k is under the cap."""
    base = {"session_id": sid, "kinds": list(kinds), "limit": limit}
    cur = harvest.lookup("list_events", sid, kinds) if harvest else None
    if not fresh(cur, updated):
        return base
    pages = 1
    while cur["more"] and pages < cap:  # an empty page (a filter that matched nothing) still has older pages: first_id is the whole page's
        older = oldest(cur["items"])
        if (cur["items"] and (older is None or older < start)) or cur["first"] is None:
            break
        nxt = harvest.lookup("list_events", sid, kinds, cur["first"])
        if nxt is None:
            return dict(base, before_id=cur["first"])
        cur, pages = nxt, pages + 1
    return None


def session_calls(why, r, saved_g, harvest, start, now):
    """(tool, args) of the calls one session still needs: its event pages, then its boundary or its get_session."""
    sid, updated, out = r["id"], r["when"], []
    dispatch = why in ("pinned", "dispatcher") and not r["parent"]  # a child's messages and summary are its dispatcher's
    stalled_child = bool(r["parent"]) and stalled(r)  # a child dispatcher that is stalled also gets its results and its last words

    def want(tool, args):
        if args is not None:
            out.append((tool, args))
    if why == "hand-started" or dispatch:
        want("list_events", event_walk(harvest, sid, USER_KINDS, updated, 2 if why == "hand-started" else DEEP_PAGES, 100, start))
    if dispatch:
        got_g = harvest.lookup("get_session", sid) if harvest else None  # answered even when dated after now, so it is not asked again
        seen_g = got_g if got_g and seen_at(got_g["when"], now) else None  # but its boundary is read only up to now
        boundary = r["boundary"] or (seen_g["boundary"] if seen_g else None) or next((p[3] for p in saved_g or [] if p[3]), None)
        if boundary:
            if not fresh(harvest.lookup("list_events", sid, USER_KINDS, None, boundary) if harvest else None, updated):
                want("list_events", {"session_id": sid, "after_id": boundary, "kinds": list(USER_KINDS), "limit": 3})
        elif not saved_g and not fresh(got_g, updated):  # no boundary, and no get_session read yet: read it, then run calls again
            want("get_session", {"session_id": sid})
    if why not in ("pinned", "dispatcher") or stalled_child:
        want("list_events", event_walk(harvest, sid, RESULT_KINDS, updated, 1, 100, start))
    if why in ("blocked", "failed") or stalled_child:
        want("list_events", event_walk(harvest, sid, ["assistant"], updated, 1, 5, start))
    return out


def calls(args):
    found = parse_args(args, (), ("--days", "--hours", "--self", "--max-sessions", "--now", "--transcript"), ("--pin",))
    span = window(found[1]) if found else None
    cap = number(found[1].get("--max-sessions", "30"), 1, 200) if found else None
    ids = ([found[1]["--self"]] if found and "--self" in found[1] else []) + (found[1].get("--pin", []) if found else [])
    if not found or not span or not cap or not all(SID.match(i) for i in ids):
        return usage()
    path, opts, notes, hide, harvest = found[0], found[1], {}, set(), None
    if "--transcript" in opts:  # with a transcript, this session is read from it: calls prints nothing for it
        own = own_transcript(opts["--transcript"], span[1], span[0], notes)
        if not own[0]:
            sys.stderr.write("ERR:no transcript of this session\n")
            return 3
        harvest, hide = own[4], ({opts["--self"]} if "--self" in opts else set())
    rows, saved = load(path, notes, span[0])
    harvest_rows(harvest, rows, notes, span[0])
    first, skipped = plan(rows, span[1], list(dict.fromkeys(ids)), cap, hide)
    out = [json.dumps({"why": "listing", "title": "", "tool": "list_sessions", "args": a}) for a in listing_calls(harvest, span[0], span[1])]
    for why, r in first:
        for tool, call_args in session_calls(why, r, saved.get(r["id"], {}).get("G"), harvest, span[1], span[0]):
            out.append(json.dumps({"why": why, "title": scrub(clean(r["title"], 200))[:50], "tool": tool, "args": call_args}))
    if skipped:
        out.append("skipped %d" % skipped)
    emit(out)
    return 0


# ---- report ----

def gather(rows, pages, start, notes, now):
    """Events of every saved page inside the window: evs[(id, series)] = [event], plus (pages read, oldest-date cuts, dropped).
    An event dated after now is not read: it is not counted, and it does not move the oldest date of its page."""
    evs, cuts, dropped, files = {}, [], 0, 0
    for sid in sorted(pages):
        for series, got in sorted(pages[sid].items()):
            if series == "G":
                continue
            seen, oldest = set(), None
            got = sorted(got, key=lambda g: g[0])
            for _, items, _, _ in got:
                files += 1
                for item in items:
                    if dated_after(item, now):
                        continue
                    ev = event(item, notes)
                    if ev is None or (ev[2] and (ev[0], ev[2]) in seen):
                        continue
                    seen.add((ev[0], ev[2]))
                    oldest = ev[1] if oldest is None else min(oldest, ev[1])
                    if ev[1] < start:
                        dropped += 1
                    else:
                        evs.setdefault((sid, series), []).append(ev)
            if series not in ("A", "B") and got[-1][2] and (oldest is None or oldest >= start):  # A and B read a fixed few events by design
                cuts.append(oldest)
    return evs, cuts, dropped, files


def anchors_of(evs):
    """The anchor uuids that compaction boundaries name: the summary event that follows each one carries that uuid."""
    out = set()
    for items in evs.values():
        for _, _, _, fields in items:
            meta = fields.get("compact_metadata")
            anchor = get_in(meta, "preserved_segment", "anchor_uuid") if isinstance(meta, dict) else None
            if isinstance(anchor, str):
                out.add(anchor)
    return out


def summary_event(ev, anchors):
    """A compaction summary: flagged as one, carrying an anchor uuid, or opening with the continuation sentence."""
    kind, _, uuid, fields = ev
    if fields.get("isCompactSummary") or (uuid is not None and uuid in anchors):
        return True
    return kind == "user" and bool(fields.get("isSynthetic")) and CONTINUED in contents(fields)[0][:400]  # a notice line may come first


def owner_messages(rows, evs, notes):
    """(owner texts, summary-list texts) as (time, session, text). Only sessions with no parent: a child's first prompt is the dispatcher's.
    The transcript (T) is read like U, but its summaries are skipped: its history is whole."""
    texts, lists, listed, anchors = [], [], set(), anchors_of(evs)
    for (sid, series), items in sorted(evs.items()):
        if series not in ("U", "B", "T") or sid not in rows or rows[sid]["parent"]:
            continue
        for ev in sorted(items, key=lambda e: e[1]):
            if series == "T" and summary_event(ev, anchors):
                continue
            if series in ("U", "T") and not summary_event(ev, anchors):
                text = owner_text(ev, notes)
                if text is not None:
                    texts.append((ev[1], sid, scrub(text)))
            else:
                text = contents(ev[3], MAX_SUMMARY)[0] or notice(ev[3])
                key = (sid, ev[2] or (ev[1], text))  # the same summary event in the U and B listings is one message list
                if key not in listed:
                    listed.add(key)
                    lists += [(ev[1], sid, scrub(line)) for line in summary_list(text)]
    return sorted(texts), sorted(lists)


def repeats_of(texts, lists, public, notes):
    """Repeat rows (times, last, text, sessions, fix class) and the number of short approvals."""
    owner, items, mine, short = [], [], {}, []
    for when, sid, text in texts:
        if APPROVALS.match(text.strip()[:40]) and len(text.split()) <= 3:
            short.append((when, sid))
        items += [(when, len(owner), sid, t, w) for t, w in statements(text)]
        mine.setdefault(sid, []).extend(w for _, w in statements(text))
        owner.append(text)
    for when, sid, text in lists:
        items += [(when, len(owner), sid, t, w) for t, w in statements(text) if not any(jaccard(w, o) >= 0.5 for o in mine.get(sid, ()))]
        owner.append(text)
    items.sort(key=lambda i: (i[0], i[1], i[3]))
    if len(items) > MAX_STATEMENTS:
        bump(notes, "statements over the %d statement cap" % MAX_STATEMENTS)
        items = items[:MAX_STATEMENTS]
    out = []
    for g in cluster(items):
        top = [w for w in sorted(g["count"], key=lambda w: (-g["count"][w], w)) if len(w) < 16 and not re.search(r"\d{5}", w)][:3]
        out.append((len(g["msgs"]), g["last"], " ".join(top) if public else g["texts"][0], len(g["sessions"]), fix_class(g["texts"])))
    if len(short) >= 2:
        out.append((len(short), max(s[0] for s in short), "short approvals (yes, ok, go)", len({s[1] for s in short}), "permission"))
    return sorted(out, key=lambda r: (-r[0], -r[1].timestamp(), r[2]))


def prompts_of(evs, root, public, notes):
    """Prompt rows (label, times, hook allows, fix class): each can_use_tool request is judged by the permissions member's decide()
    on its own input, then counted with the requests that share its text and verdict."""
    asked = []
    for (sid, series), items in sorted(evs.items()):
        for ev in items:
            got = request(ev[3]) if ev[0] == "control_request" else None
            if got and isinstance(got[1], str):
                shown = tool_text(got[1], got[2])
                if public and not (isinstance(got[2], dict) and isinstance(got[2].get("command"), str)):
                    shown = (shown[0], "")  # public: a first text input may be message text; only a command's first word is kept
                asked.append((shown, got[1], got[2]))
    module, cfg = permission_module(notes) if asked else None, None
    if module:
        doc, ok = read_json(os.path.join(root, ".claude/permissions.json"), {}, {"files": 0, "bytes": 0})
        cfg = config_of(doc) if ok else None
    seen = {}
    for shown, name, data in asked:
        verdict = "unknown"
        if module:
            try:
                verdict = "yes" if cfg and module.decide(name, data, cfg) else "no"
            except Exception:
                verdict = "no"
        seen[shown + (verdict,)] = seen.get(shown + (verdict,), 0) + 1
    out = []
    for (tool, cmd, verdict), n in sorted(seen.items(), key=lambda p: (-p[1], p[0])):
        label = tool + " " + (re.sub(r"[^A-Za-z0-9_.-].*", "", cmd) if public else cmd)
        out.append((label.strip(), n, verdict, {"yes": "covered", "no": "permission"}.get(verdict, "todo")))
    return out


def baseline_entry(entry):
    """(name, task, pattern) of a valid baseline entry, else None. The pattern is compiled case-insensitively."""
    if not isinstance(entry, dict):
        return None
    name, task, pattern = entry.get("name"), entry.get("task"), entry.get("pattern")
    if not (isinstance(name, str) and 0 < len(name) <= 60 and isinstance(task, str) and 0 < len(task) <= 10
            and isinstance(pattern, str) and 0 < len(pattern) <= 200):
        return None
    try:
        return name, task, re.compile(pattern, re.I)
    except (re.error, ValueError, OverflowError, RecursionError):
        return None


def baseline_rows(path, texts, lists, public, notes):
    """Rows of the Baseline table: each entry of the baseline file counted over the owner messages (first 300 characters) and the
    summary items. Public output shows each name as theme <k>. A bad entry, or one past the cap, is counted under Not read."""
    doc, ok = read_json(path, notes, {"files": 0, "bytes": 0})
    if not ok:
        return []
    if not isinstance(doc, list):
        bump(notes, "baseline files that are not a list")
        return []
    if len(doc) > BASELINE_MAX:
        bump(notes, "baseline entries over the 30 entry cap", len(doc) - BASELINE_MAX)
    pool = [(when, text[:300]) for when, _, text in texts + lists]
    out = []
    for i, entry in enumerate(doc[:BASELINE_MAX]):
        spec = baseline_entry(entry)
        if spec is None:
            bump(notes, "baseline entries that are not valid")
            continue
        name, task, pattern = spec
        hits = [when for when, text in pool if pattern.search(text)]
        shown = "theme %d" % (i + 1) if public else name
        out.append([code(shown), code(task), str(len(hits)) if hits else GONE, day(max(hits)) if hits else "-"])
    return out


def table(title, head, body, limit):
    out = ["**" + title + "**", "", "| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
    out += ["| " + " | ".join(r) + " |" for r in body[:limit]] or ["| none" + " | -" * (len(head) - 1) + " |"]
    out += [""] + (["%d more" % (len(body) - limit), ""] if len(body) > limit else [])
    return out


def counts_of(root):
    """Allow-rule counts only, never the rules; and the permissions config."""
    out, budget = [], {"files": 0, "bytes": 0}
    for name, label in ((".claude/settings.json", "settings"), (".claude/settings.local.json", "local settings")):
        allow = get_in(read_json(os.path.join(root, name), {}, budget)[0], "permissions", "allow")
        out.append("%d in %s" % (len(allow) if isinstance(allow, list) else 0, label))
    doc, ok = read_json(os.path.join(root, ".claude/permissions.json"), {}, budget)
    cfg = config_of(doc) if ok else None
    out.append("%d read-only commands in permissions.json" % (len(cfg.get("commands", [])) if cfg else 0))
    return "Allow rules (counts only): " + ", ".join(out)


def report_args_ok(opts):
    """--self is a session id, and --transcript comes with --self: the transcript's events belong to that session's row."""
    return ("--self" not in opts or bool(SID.match(opts["--self"]))) and ("--transcript" not in opts or "--self" in opts)


def report(args):
    found = parse_args(args, ("--public", "--questions"), ("--days", "--hours", "--root", "--rows", "--now", "--self", "--transcript", "--baseline"))
    span = window(found[1]) if found else None
    limit = number(found[1].get("--rows", str(ROWS)), 1, 200) if found else None
    if not found or not span or not limit or not report_args_ok(found[1]):
        return usage()
    path, opts, notes = found[0], found[1], {}
    root, public, start, now = opts.get("--root", "."), "--public" in opts, span[1], span[0]
    rows, pages = load(path, notes, now)
    self_id = opts.get("--self")
    own = own_transcript(opts["--transcript"], start, now, notes) if "--transcript" in opts else None
    if own is not None and not own[0]:
        bump(notes, "!this session's transcript was not found")
    elif own is not None and own[2] and own[2] > start:
        bump(notes, "!this session's transcript starts at %s UTC" % minute(own[2]))
    harvest = own[4] if own is not None else None
    harvest_rows(harvest, rows, notes, now)
    harvest_pages(harvest, pages, notes)
    if not rows and not pages:
        bump(notes, "!no session listing was given (Codex has none): nothing about sessions was read")
    own_read = bool(own and own[0])
    if own_read:
        rows.setdefault(self_id, pinned_row(self_id))
    kids = {r["parent"] for r in rows.values() if r["parent"]}
    inside = [r for r in sorted(rows.values(), key=lambda r: (r["when"] or start, r["id"]), reverse=True) if r["when"] is None or r["when"] >= start]
    for sid in pages:
        if sid not in rows:
            bump(notes, "sessions with event pages that are not in the listing")
    evs, cuts, dropped, files = gather(rows, pages, start, notes, now)
    if own_read:  # the transcript is this session's whole history: its saved U and B pages would count the same messages again
        for series in ("U", "B"):
            evs.pop((self_id, series), None)
        evs[(self_id, "T")] = own[1]
        files += own[3]
    texts, lists = owner_messages(rows, evs, notes)
    repeats = repeats_of(texts, lists, public, notes)
    baseline = baseline_rows(opts["--baseline"], texts, lists, public, notes) if "--baseline" in opts else None
    blocked, hand = [], []
    for r in inside:
        if r["id"] == self_id:  # the session that runs the audit is read from its transcript, not listed as a child or a hand start
            continue
        mix = sorted(evs.get((r["id"], "R"), []) + evs.get((r["id"], "A"), []), key=lambda e: e[1])
        if r["parent"] and stalled(r):
            blocked.append((r, blocked_class(r, mix)))
            if not mix:
                bump(notes, "blocked children without event pages")
        elif not r["parent"] and r["id"] not in kids:
            hand.append((r, blocked_class(r, mix) if stalled(r) else None))
            if (r["id"], "U") not in evs:
                bump(notes, "sessions started by hand without a first message page")
        elif r["id"] in kids and r["id"] not in pages:
            bump(notes, "dispatcher sessions without event pages")
    prompts = prompts_of(evs, root, public, notes)
    repo = None
    doc, ok = read_json(os.path.join(root, ".claude/stack.json"), {}, {"files": 0, "bytes": 0})
    if ok and isinstance(doc, dict) and isinstance(doc.get("repo"), str) and REPO.match(doc["repo"]):
        repo = doc["repo"]
    if "--questions" in opts:
        return ask(repo, sum(1 for r in repeats if r[4] == "todo"), sum(1 for p in prompts if p[2] == "no"))
    if cuts:  # one line for all the cuts, with the latest one
        known = [c for c in cuts if c]
        latest = "older than %s UTC not read" % minute(max(known)) if known else "date unknown"
        bump(notes, "!%d event %s cut; the latest cut: %s" % (len(cuts), "list was" if len(cuts) == 1 else "lists were", latest))
    if dropped:
        bump(notes, "events before the window were skipped", dropped)
    unread = [k[1:] if k.startswith("!") else "%s: %d" % (k, v) for k, v in notes.items()]
    known = [c for c in cuts if c]
    back = "back to date unknown" if len(known) < len(cuts) else "back to %s UTC" % day(max(known) if known else start) if files else "no date reached"
    waiting = sum(1 for _, c in blocked if c[0] in ("permission prompt", "owner question", "login or secret", "network"))
    reads = sum(1 for r in inside if any(k != "G" for k in pages.get(r["id"], {}))) + own_read
    step = "1. Answer the %d session%s waiting on you in the [session list](https://claude.ai/code)." % (waiting, "" if waiting == 1 else "s")
    lines = ["What you need to do", step, ""] if waiting else []  # no step: the reply says nothing about it
    lines += ["Read %d sessions, %d pages, %s: checked" % (reads, files, back),
              "%d repeats, %d blocked children, %d prompts: checked" % (len(repeats), len(blocked), sum(p[1] for p in prompts)),
              "Not read: %d items, listed under Audit tables: not checked" % len(unread) if unread else "Everything in the window was read: checked"]
    name = lambda kind, i, r: code("%s %d" % (kind, i + 1) if public else r["title"])
    # GitHub folds the tables; chat shows HTML tags as text, so the reply there gets a plain label
    lines += ["", "<details><summary>Audit tables</summary>" if public else "**Audit tables**", ""]
    lines += table("Repeats", ["Repeat", "Times", "Sessions", "Last", "Fix class"],
                   [[code(t), str(n), str(s), day(w), c] for n, w, t, s, c in repeats], limit)
    lines += table("Blocked children", ["Blocked child", "Class", "Detail", "Since"],
                   [[name("child", i, r), c[0], code(c[1] if public else (c[1] + " " + c[2]).strip()), day(r["when"]) if r["when"] else "-"]
                    for i, (r, c) in enumerate(blocked)], limit)
    first = lambda r: next((t for _, s, t in texts if s == r["id"]), "not read")
    lines += table("Started by hand", ["Started by hand", "First message", "Stalled because"],
                   [[name("session", i, r), "`omitted`" if public else code(first(r)),
                     code(c[0] if public else (c[0] + ": " + c[1] + " " + c[2]).strip(": ")) if c else code("not stalled (%s)" % (r["bucket"] or "unknown"))]
                    for i, (r, c) in enumerate(hand)], limit)
    lines += table("Prompts", ["Prompt", "Times", "Hook allows", "Fix class"], [[code(p[0]), str(p[1]), p[2], p[3]] for p in prompts], limit)
    if baseline is not None:  # every entry (at most 30) is shown; an entry past the cap is counted under Not read
        lines += table("Baseline", ["Name", "Task", "Times", "Last"], baseline, BASELINE_MAX)
    lines += [counts_of(root), "", "Not read:"] + ["- " + k for k in unread + [CONSTANT[1:]]] + (["", "</details>"] if public else [])
    emit([safe_line(x) for x in lines])
    return 0


def throughput_rows(path, notes, budget):
    """The dicts of a saved JSON file (a list, or a page with data), else []; a file that is not read is counted."""
    doc, ok = read_json(path, notes, budget)
    got = page_items(doc) if ok else None
    if ok and got is None:
        bump(notes, "files with an unknown shape")
    node = doc.get("ccr") if ok and isinstance(doc, dict) and isinstance(doc.get("ccr"), dict) else doc
    full = node.get("data") if ok and isinstance(node, dict) else node
    if isinstance(full, list) and len(full) > MAX_ITEMS:
        bump(notes, "rows past the %d-row cap" % MAX_ITEMS, len(full) - MAX_ITEMS)
    if got and got[1]:
        bump(notes, "pages with more rows than were saved (has_more)")
    return [r for r in got[0] if isinstance(r, dict)] if got else []


def running_hours(kids, start, now):
    """Hours of the window, counted by how many child sessions overlap each hour: one count per bucket."""
    hour, tick = datetime.timedelta(hours=1), datetime.timedelta(microseconds=1)
    slots = int((now - start + hour - tick) / hour)
    steps = [0] * (slots + 1)
    for made, ended in kids:
        if ended <= start:
            continue
        first = max(0, int((made - start) / hour)) if made >= start else 0
        last = min(slots - 1, int((min(ended, now) - start - tick) / hour))
        if first <= last:
            steps[first] += 1
            steps[last + 1] -= 1
    out, live = [0] * len(BUCKETS), 0
    for i in range(slots):
        live += steps[i]
        for j, (_, low, high) in enumerate(BUCKETS):
            if live >= low and (high is None or live <= high):
                out[j] += 1
    return out


def median(values):
    ordered = sorted(values)
    mid = len(ordered) // 2
    return ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2


def throughput(args):
    """Child sessions running per hour, median minutes from child start to merge, and the review FAIL share. Local files only."""
    found = parse_args(args, (), ("--days", "--hours", "--now", "--sessions", "--prs"))
    span = window(found[1]) if found else None
    if not found or not span:
        return usage()
    path, opts, notes, budget = found[0], found[1], {}, {"files": 0, "bytes": 0}
    now, start = span
    sessions = throughput_rows(opts.get("--sessions", os.path.join(path, "throughput-sessions.json")), notes, budget)
    prs = throughput_rows(opts.get("--prs", os.path.join(path, "throughput-prs.json")), notes, budget)
    kids, by_id, by_pr = [], {}, {}
    for raw in sessions:  # a child has a parent; its PR is the session's `pr` number or the PR's `session` id
        made, ended = parse_ts(raw.get("created_at")), parse_ts(raw.get("ended_at")) or now
        if isinstance(raw.get("id"), str) and (raw.get("parent") or raw.get("parent_session_id")) and made and made <= now and ended >= made:
            kids.append((made, ended))
            by_id[raw["id"]] = made
            if isinstance(raw.get("pr"), int) and not isinstance(raw.get("pr"), bool):
                by_pr[raw["pr"]] = made
    minutes, fails, verdicts = [], 0, 0
    for raw in prs:
        merged, opened = parse_ts(raw.get("merged_at")), parse_ts(raw.get("created_at"))
        when = merged or opened
        if when is None or not start <= when <= now:
            continue
        made = by_pr.get(raw.get("number")) or by_id.get(raw.get("session"))
        if merged and made and merged >= made:
            minutes.append((merged - made).total_seconds() / 60)
        comments = raw.get("comments")
        for item in comments if isinstance(comments, list) else []:
            body = item.get("body") if isinstance(item, dict) else item
            for line in body.splitlines() if isinstance(body, str) else []:
                hit = VERDICT.match(line.strip())
                verdicts += bool(hit)
                fails += bool(hit and hit.group(1) == "FAIL")
    mid = median(minutes) if minutes else None
    rows = [["hours with %s child sessions" % label, str(n)] for (label, _, _), n in zip(BUCKETS, running_hours(kids, start, now))]
    rows.append(["median minutes from start to merge", "n/a" if mid is None else ("%d" % mid if mid == int(mid) else "%.1f" % mid)])
    rows.append(["review FAIL share", "%d%% (%d of %d)" % (round(100 * fails / verdicts), fails, verdicts) if verdicts else "n/a"])
    lines = table("Throughput, %s to %s UTC" % (minute(start), minute(now)), ["Measure", "Value"], rows, len(rows))
    emit([safe_line(x) for x in lines + (["Not read:"] + ["- %s: %d" % kv for kv in notes.items()] + [""] if notes else [])])
    return 0


def ask(repo, todo, refused):
    out = []
    noun = lambda n, word="task": word if n == 1 else word + "s"
    if repo and todo:
        out.append({"question": "File %d %s in %s for the requests you repeat and a skill could cover?" % (todo, noun(todo), repo),
                    "options": [{"label": "File them", "effect": "Opens %d %s in %s only; changes no permission, config or session." % (todo, noun(todo), repo)},
                                {"label": "Not now", "effect": "Files nothing."}], "no_answer": "Nothing is filed."})
    if repo and refused:
        out.append({"question": "File one task in %s for the %d %s the read-only hook does not allow?" % (repo, refused, noun(refused, "prompt")),
                    "options": [{"label": "File it", "effect": "Opens one task in %s only; changes no permission, config or session." % repo},
                                {"label": "Not now", "effect": "Files nothing."}], "no_answer": "Nothing is filed."})
    emit([safe_line(json.dumps(q)) for q in out[:3]])
    return 0


def usage():
    sys.stderr.write("ERR:usage; see --help\n")
    return 2


def main(argv=None):
    words = sys.argv[1:] if argv is None else list(argv)
    if "-h" in words or "--help" in words:
        emit([USAGE.rstrip("\n")])
        return 0
    if words[:1] not in (["calls"], ["report"], ["throughput"]):
        return usage()
    try:
        return {"calls": calls, "report": report, "throughput": throughput}[words[0]](words[1:])
    except Exception:
        sys.stderr.write("ERR:audit failed\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
