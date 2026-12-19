---
name: permissions
description: >-
  Read-only shell commands never prompt the owner. Use when the owner asks to stop permission prompts for reads,
  or when setup offers the permissions member.
---

# Permissions

A `PreToolUse` hook allows a read-only call or says nothing, so the normal prompt runs. It never denies.
`<skill dir>` is the directory holding this file. Codex has no hook: it gets printed prefix rules.
Database access is never allowed: Claude does not query a database; see the stack rule.

## Shell

One simple command, no operator, expansion or glob: git reads (`diff`, `log`, `show`, `blame` need `--no-textconv` first; `diff` also `--no-ext-diff`;
`log` and `show` also `--no-show-signature`), `gh api` GET (`-f` or `-F` need an explicit `-X GET`; never `graphql`),
`ls cat head tail wc stat du find grep`, and `commands`.
Secret-like paths, absolute paths, `..` and extra Bash inputs such as `_host` fall through.
A project symlink pointing outside it is read through; the sandbox is the boundary.
Git reads run helpers set in the repository's own `.git/config` (fsmonitor, filters, gpg); that untracked file is trusted like `commands`.

## Config

`.claude/permissions.json`, written by setup after a yes; without it the hook does nothing.

```json
{"commands": ["python3 evals/run.py --check"]}
```

`python3 -I <skill dir>/scripts/permissions.py rules codex` prints prefix rules,
which allow extra flags after a configured command; the hook does not. An old `sql` key is ignored.
