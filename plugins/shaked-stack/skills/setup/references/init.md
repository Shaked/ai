# Stack config

```sh
python3 -I '<skill dir>/scripts/stack-config.py' init --repo '<repo>' --owner-login '<login>' --owner-name '<name>'
```

Then, in the host checkout: `python3 -I '<skill dir>/scripts/stack-config.py' session`. It declares the stack in `.claude/settings.json` and adds `.claude/worktrees/` to `.gitignore`. Codex: add `--runtime codex`; only the `.gitignore` line is written (no session-start step).

Add `--telegram` only on a yes. An existing file is never overwritten; the script prints the missing keys. Keys: [config.md](config.md).
Write a `'` inside a value as `'\''`.
Old string roles: make each `{tier, effort}`.
