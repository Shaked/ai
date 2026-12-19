"""Check a finding issue body against templates/finding-issue.md, bare or under "## Details" of a reply template.

Usage: python3 -I finding-check.py <file>. Exit 0 when it passes, 1 with one finding per line, 2 for wrong usage or an
unreadable file. Stdlib only, no network.
"""

import re
import sys

HEADINGS = ["What is over", "The numbers", "Likely cause", "What was done", "Links"]
CAUSES = ["slow setup step", "flaky test", "real failure", "slow external service", "more traffic", "unknown"]
NUMBER_LABELS = ["Now", "Limit", "Last week", "Over since"]


def section(text, name):
    parts = re.split(rf"^## {re.escape(name)}[ \t]*$", text, maxsplit=1, flags=re.M)
    return re.split(r"^## ", parts[1], maxsplit=1, flags=re.M)[0] if len(parts) > 1 else ""


def check(raw):
    """Findings as (rule, message). Rules: headings, numbers, cause, limit, links."""
    # A project that requires reply templates puts the five sections under "## Details" as "### " headings.
    details = re.search(r"^## Details[ \t]*$", raw, re.M)
    text = re.sub(r"^### ", "## ", raw[details.end():], flags=re.M) if details else raw
    findings = []
    found = re.findall(r"^## (.+?)\s*$", text, re.M)
    if found != HEADINGS:
        findings.append(("headings", f"headings must be exactly: {', '.join(HEADINGS)}"))
    numbers = section(text, "The numbers")
    for label in NUMBER_LABELS:
        if not re.search(rf"^- {label}: \S", numbers, re.M):
            findings.append(("numbers", f'"The numbers" needs a line "- {label}: ..."'))
    if not re.search(r"^- Now: .*\(.*\bchecked\b", numbers, re.M):
        findings.append(("numbers", 'the "Now" line must say "checked" or "not checked"'))
    cause = section(text, "Likely cause").strip()
    if not any(re.match(rf"{re.escape(c)}: \S", cause) for c in CAUSES):
        findings.append(("cause", f'"Likely cause" must start with one of: {", ".join(CAUSES)}, then a colon and the evidence'))
    if not re.search(r"^No limit was changed\.$", section(text, "What was done"), re.M):
        findings.append(("limit", '"What was done" must say "No limit was changed."'))
    if not re.search(r"https://\S+", section(text, "Links")):
        findings.append(("links", '"Links" needs at least one https link'))
    return findings


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("usage: finding-check.py <file>", file=sys.stderr)
        return 2
    try:
        with open(argv[0], encoding="utf-8") as handle:
            text = handle.read()
    except (OSError, UnicodeDecodeError) as error:
        print(f"finding-check: cannot read {argv[0]} ({type(error).__name__})", file=sys.stderr)
        return 2
    findings = check(text)
    for rule, message in findings:
        print(f"{rule}: {message}")
    print(f"finding-check: {len(findings)} finding(s)" if findings else "finding-check: OK")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
