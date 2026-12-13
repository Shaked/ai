"""One owner update, built once and knowing no channel. Stdlib only; no network, no environment reads.

A message is plain data (references/message.schema.json). `prepare` hides secrets and control characters,
`layout` fills `templates/<kind>.txt` from it, and a channel module (channels/) formats the pieces.
"""

import json
from pathlib import Path
import re
import unicodedata

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
SCHEMA = json.loads((SKILL / "references" / "message.schema.json").read_text())
KINDS = SCHEMA["x-kinds"]
LIMITS = SCHEMA["x-limits"]
LEGACY = ("status", "needs-you", "handoff", "incident")  # the kinds the old flags build

STATUS_HEADLINES = {
    "deploy-live": "Production is live", "preview-ready": "Preview is ready",
    "review-started": "Review started", "pr-merged": "PR merged",
    "release-published": "Release published", "issue-closed": "Issue closed",
}
ASK_HEADLINES = {"issue": "An issue needs you", "pr": "A PR needs you"}  # the flags use only these; a message file may also use headlines[<kind>]
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]+")
INVISIBLE = re.compile(r"[­؜᠎​-‏‪-‮⁠-⁩﻿]")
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
HTTPS = re.compile(r"(?i)https:/{2}([A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?)(?::443)?(?:[/?#].*)?")
PREFIX = r"(?:feat|fix|chore|docs|refactor|perf|test|ci|build|style|revert)(?:\([^)]*\))?!?:"
TITLE_STEPS = (
    r"^(?:\(#\d+\)|#\d+:?|(?!(?:19|20)\d\d:)\d{1,5}:)\s*",  # a leading number, but not a year
    rf"^{PREFIX}\s*",
    r"\s*\((?:implements|closes|fixes|resolves)\b[^)]*\)$",
    r"\s*\(#\d+\)$",
    r"\s*(?:closes|fixes|resolves|implements)\s+#\d+$",
)
SLOT = re.compile(r"\{([^}]+)\}")


def clean(value, limit):
    text = (value or "").encode("utf-8", "ignore").decode()  # drops lone surrogates
    text = CONTROL.sub(" ", INVISIBLE.sub("", unicodedata.normalize("NFKC", text))).strip()
    text = re.sub(r"\s+", " ", text)
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def scrub(value, limit, names=(), secrets=()):
    text = clean(value, 1000)
    for secret in secrets:
        text = text.replace(secret, "[hidden]")
    for pattern, repl in SCRUB:
        text = pattern.sub(repl, text)
    for name in filter(None, names):
        text = re.sub(rf"\b{re.escape(name)}\b", "[user]", text, flags=re.IGNORECASE)
    return clean(text, limit)


def unquote(text):
    raw = re.sub(rb"%([0-9A-Fa-f]{2})", lambda m: bytes([int(m[1], 16)]), text.encode())
    return raw.decode("utf-8", "replace")


def https_host(url, secrets=()):
    """Host of a plain https URL; None with userinfo, a port, spaces, backslashes or secret-shaped text."""
    url = url or ""
    try:
        url.encode("utf-8")
    except UnicodeEncodeError:
        return None
    if len(url) > 500:
        return None
    if any(secret in u for secret in secrets for u in (url, unquote(url))):
        return None
    if any(SECRET_PARAM.search(u) or any(p.search(u) for p, _ in SCRUB[:4]) for u in (url, unquote(url))):
        return None
    if CONTROL.search(url) or INVISIBLE.search(url) or re.search(r"[\s\\]", url):
        return None
    found = HTTPS.fullmatch(url)
    return found[1].lower() if found else None


def problems(value, schema, path="message"):
    """Tiny validator for the schema keywords the message schema uses."""
    out = []
    if "enum" in schema and value not in schema["enum"]:
        out.append(f"{path}: not one of {schema['enum']}")
    kinds = {"object": dict, "array": list, "string": str, "boolean": bool}
    if "type" in schema and not isinstance(value, kinds[schema["type"]]):
        return out + [f"{path}: expected {schema['type']}"]
    if isinstance(value, str):
        if len(value) > schema.get("maxLength", len(value)):
            out.append(f"{path}: longer than {schema['maxLength']}")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            out.append(f"{path}: does not match {schema['pattern']}")
    if isinstance(value, list):
        if len(value) > schema.get("maxItems", len(value)):
            out.append(f"{path}: more than {schema['maxItems']} items")
        for i, item in enumerate(value):
            out += problems(item, schema.get("items", {}), f"{path}[{i}]")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        out += [f"{path}.{k}: missing" for k in schema.get("required", []) if k not in value]
        if schema.get("additionalProperties") is False:
            out += [f"{path}.{k}: unknown" for k in value if k not in props]
        for key, sub in props.items():
            if key in value:
                out += problems(value[key], sub, f"{path}.{key}")
    return out


def clean_title(raw, limit=120, capital=True):
    """The change in plain words: no number, type prefix or '(Implements #n)'; first letter capital; cut to limit."""
    title = raw.strip()
    while True:
        before = title
        for step in TITLE_STEPS:
            title = re.sub(step, "", title, flags=re.I)
        if title == before:
            break
    first = title.split(" ", 1)[0]
    if capital and not re.search(r"[A-Z]", first[1:]):  # "iPhone" keeps its case
        title = title[:1].upper() + title[1:]
    return title[:limit].rstrip()


def squash(text):
    return re.sub(r"\s+", " ", text).strip().lower()


def kept_facts(message, title):
    """Facts that say something new: not equal to the app, headline, title or an earlier fact, and not a
    single word they already contain."""
    kept, seen = [], [message["app"], message["headline"]["text"], title]
    for fact in message.get("facts", []):
        low = squash(fact)
        word = re.compile(rf"(?<!\w){re.escape(low)}(?!\w)")
        repeat = any(low == squash(other) or (" " not in low and word.search(squash(other))) for other in seen if other)
        if low and not repeat:
            kept.append(fact)
            seen.append(fact)
    return kept


def fact_lines(facts):
    lines, run = [], []
    for fact in facts + [None]:
        if fact is not None and len(fact) <= LIMITS["shortFact"]:
            run.append(fact)
            continue
        if run:
            lines.append(" · ".join(run))
            run = []
        if fact is not None:
            lines.append(fact)
    return lines


def check_lines(checks):
    if not checks:
        return []
    failed = [c for c in checks if not c["ok"]]
    if not failed:
        return ["All checks passed"]
    top, size = LIMITS["checkLines"], LIMITS["checkLine"]
    lines = [(c["name"] + (": " + c["note"] if c.get("note") else ""))[:size] for c in failed[:top]]
    if len(failed) > top:
        lines.append(f"and {len(failed) - top} more")
    return lines


def use_lines(text):
    """The first two `Use:` lines of a changelog entry or pull request body; none when there is no such line."""
    found = re.findall(r"^[ \t]*Use:[ \t]*(\S.*)$", text or "", re.M)
    return [clean(line, 140) for line in found[:2] if clean(line, 140)]


def prepare(message, cfg):
    """A copy with control characters and newlines gone, secrets and names hidden, text cut to its limit."""
    hide = {"names": (cfg.get("ownerLogin", ""), cfg.get("ownerName", "")), "secrets": cfg.get("secrets", [])}

    def hid(text, limit):
        return scrub(text, limit, **hide)

    out = {"kind": message["kind"], "app": clean(message["app"], 40)}
    out["headline"] = {"text": hid(message["headline"]["text"], 120), "url": message["headline"]["url"]}
    commit = re.sub(r"[^0-9a-f]", "", message.get("commit", ""))[:7]  # only from_flags sets it; a file cannot
    title = clean_title(hid(message.get("title", ""), 1000), 119 - len(commit) if commit else 120, not commit)
    out["title"] = f"{commit} {title}".strip()
    out["facts"] = [f for f in (hid(t, 300) for t in message.get("facts", [])) if f]
    out["needsYou"] = hid(message.get("needsYou", ""), 120)
    out["howTo"] = [t for t in (hid(t, 140) for t in message.get("howTo", [])) if t]
    health = cfg.get("options", {}).get(out["kind"], {}).get("health", True)
    out["checks"] = [{"name": hid(c["name"], 200), "ok": c["ok"], "note": hid(c.get("note", ""), 200)}
                     for c in message.get("checks", [])] if health else []
    out["links"] = [{"label": hid(x["label"], 200), "url": x["url"]} for x in message.get("links", [])]
    if "picture" in message:
        out["picture"] = {"path": message["picture"]["path"]}
    return out


def layout(message, template, fmt):
    """Fill a template from a prepared message. fmt has esc(text), bold(text) and link(label, url)."""
    kind = KINDS[message["kind"]]
    failed = sum(1 for c in message.get("checks", []) if not c["ok"])
    emoji, headline = kind["emoji"], message["headline"]["text"]
    if failed and "failed" in kind:
        emoji = kind["failed"]["emoji"]
        headline += kind["failed"]["suffix"][failed > 1].format(n=failed)
    title = message.get("title", "")
    how = [("Try it: " if i == 0 else "") + t for i, t in enumerate(message.get("howTo", []))]
    joined = clean(f"{headline}: {title}" if title else headline, 120)
    url = message["headline"]["url"]
    slots = {
        "emoji": [emoji],
        "app": [fmt.bold(message["app"])],
        "headline": [fmt.link(headline, url)],
        "headline+title": [fmt.link(joined, url)],
        "title": [fmt.esc(title)] if title else [],
        "facts": [fmt.esc(t) for t in fact_lines(kept_facts(message, title))],
        "needsYou": [fmt.esc("Needs you: " + message["needsYou"])] if message.get("needsYou") else [],
        "howTo": [fmt.esc(t) for t in how],
        "checks": [fmt.esc(t) for t in check_lines(message.get("checks", []))],
        "links": [" · ".join(fmt.link(x["label"], x["url"]) for x in message["links"])] if message.get("links") else [],
    }
    blocks = []
    for block in template.rstrip("\n").split("\n\n"):
        lines = []
        for line in block.split("\n"):
            whole = re.fullmatch(r"\{([^}]+)\}", line)
            if whole:
                lines += slots[whole.group(1)]
            else:  # a mixed line holds only one-line slots
                lines.append(SLOT.sub(lambda m: slots[m.group(1)][0], line))
        if lines:
            blocks.append(lines)
    if sum(len(b) for b in blocks) <= 3:
        return "\n".join(line for b in blocks for line in b)
    return "\n\n".join("\n".join(b) for b in blocks)


def template(kind):
    return (SKILL / "templates" / f"{kind}.txt").read_text()


def from_flags(cfg, args):
    """The message the old flags describe (--kind status, needs-you, handoff, incident)."""
    hide = {"names": (cfg["ownerLogin"], cfg["ownerName"]), "secrets": cfg["secrets"]}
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
        headline = "Handoff"
    else:
        headline = title
    out = {"kind": kind, "app": cfg["app"], "headline": {"text": headline, "url": args.url}}
    if kind == "status":
        out["commit"] = re.sub(r"[^0-9a-f]", "", (args.commit or "").lower())[:7]
        out["title"] = title
    elif kind == "needs-you":
        out["needsYou"] = scrub(args.line, 120, **hide) or "open it and answer"
    else:
        if kind == "handoff":
            out["title"] = title
        fact = scrub(args.line, 200 if kind == "handoff" else 120, **hide)
        if fact:
            out["facts"] = [fact]
        if args.needs:
            out["needsYou"] = scrub(args.needs, 120, **hide)
    if kind != "needs-you":
        out["links"] = [{"label": https_host(u, cfg["secrets"]) or "link", "url": u} for u in args.link[:3]]
    return out


def read_limited(path):
    with open(path, "rb") as handle:
        return handle.read(LIMITS["fileBytes"] + 1)


def read_text(path):
    """The first fileBytes of a text file (a changelog entry or pull request body), for use_lines."""
    try:
        return read_limited(path)[: LIMITS["fileBytes"]].decode("utf-8", "replace")
    except OSError:
        raise ValueError("message")


def from_file(path, cfg, use_file=None):
    """Read and check a message file. Any problem is ValueError("message")."""
    try:
        raw = read_limited(path)
        if len(raw) > LIMITS["fileBytes"]:
            raise ValueError("message")
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("message")
        data["app"] = cfg["app"]
        if use_file is not None:
            data["howTo"] = use_lines(use_file)
        if problems(data, SCHEMA):
            raise ValueError("message")
        words = KINDS[data["kind"]]["headline"]
        if isinstance(words, list) and data["headline"]["text"] not in [*words, cfg["headlines"].get(data["kind"])]:
            raise ValueError("message")
    except (OSError, ValueError, RecursionError, KeyError, TypeError):
        raise ValueError("message")
    return data
