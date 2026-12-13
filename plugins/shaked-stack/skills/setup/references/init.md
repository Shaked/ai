# Stack config

```sh
python3 -I '<skill dir>/scripts/stack-config.py' init --repo '<repo>' --owner-login '<login>' --owner-name '<name>'
```

Then, from the host checkout, `python3 -I '<skill dir>/scripts/stack-config.py' session` (Codex: add `--runtime codex`). On Claude Code it declares the stack in `.claude/settings.json`; both runtimes add `.claude/worktrees/` to `.gitignore`.

Add `--telegram` only on a yes. An existing file is never overwritten; the script prints the missing keys. Keys: [config.md](config.md).
Write a `'` inside a value as `'\''`.
Old string roles: make each `{tier, effort}`.
