# Stack config

```sh
python3 -I '<skill dir>/scripts/stack-config.py' init --repo '<repo>' --owner-login '<login>' --owner-name '<name>'
```

Then, in the host checkout: `python3 -I '<skill dir>/scripts/stack-config.py' session`. It writes `.claude/settings.json` (stack, SessionStart hook), `scripts/cloud-plugins.sh` if missing, and `.claude/worktrees/` in `.gitignore`. Codex: add `--runtime codex`; it writes only `.gitignore`.

Then `set 'members.<name>' on` per chosen optional member (a board needs `dispatcher-board`), `set 'assistants.<name>' '<roles>'` per assistant ([edit.md](edit.md)).

Add `--telegram` only on a yes. An existing file is never overwritten; the script prints the missing keys. Keys: [config.md](config.md).
Write a `'` inside a value as `'\''`.
Host `AGENTS.md`: its first line is "Requires the stack and its required skills."
