---
name: permissions
description: >-
  Read-only shell commands and read-only database queries never prompt the owner. Use when the owner asks to stop
  permission prompts for reads, or when setup offers the permissions member.
---

# Permissions

A `PreToolUse` hook allows a read-only call or says nothing, so the normal prompt runs. It never denies.
`<skill dir>` is the directory holding this file. Codex has no hook: it gets printed prefix rules.

## Database

1. First: a read-only database role (`SELECT` grants only, a statement timeout, a read replica if any) and one allow rule
   naming the one query tool bound to it. The owner creates the role by hand; no session creates it or reads its secret.
2. Fallback: for the tools in `sql.tools` the hook allows exactly one `SELECT`, `EXPLAIN` or `SHOW`.
   Comments, dollar quoting, backslashes, `INTO`, `FOR UPDATE`, a writing CTE and any function off its short list fall through.
   The parser cannot see views, operators, casts or `t.f` function calls; only the role makes reads safe.

## Shell

One simple command, no operator, expansion or glob: git reads (`diff`, `log`, `show`, `blame` need `--no-textconv` first; `diff` also `--no-ext-diff`;
`log` and `show` also `--no-show-signature`), `gh api` GET (`-f` or `-F` need an explicit `-X GET`; never `graphql`),
`ls cat head tail wc stat du diff find grep`, and `commands`.
Secret-like paths, absolute paths and `..` fall through, as do extra Bash inputs such as `_host`.
A symlink inside the project that points outside it is read through; the read-only role or the sandbox is the boundary.
Git reads run helpers set in the repository's own `.git/config` (fsmonitor, filters, gpg); that untracked file is trusted like `commands`.

## Config

`.claude/permissions.json`, written by setup after a yes; without it the hook does nothing.

```json
{"commands": ["python3 evals/run.py --check"], "sql": {"role": "<tool>", "tools": {"<tool>": "<input field>"}}}
```

`python3 -I <skill dir>/scripts/permissions.py rules claude` prints the role tool's allow entry; `rules codex` prints prefix rules.
Codex prefix rules allow extra flags after a configured command; the hook does not.
