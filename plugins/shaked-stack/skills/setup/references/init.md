# Stack config

```sh
python3 -I '<skill dir>/scripts/stack-config.py' init --repo '<repo>' --owner-login '<login>' --owner-name '<name>'
```

Then `set 'members.<name>' on` per chosen optional member (a board needs `dispatcher-board`), `set 'assistants.<name>' '<roles>'` per assistant ([edit.md](edit.md)).

Run `session` from the host after selections. Claude writes `.claude/settings.json` (plugins, SessionStart), missing `scripts/cloud-plugins.sh` and ignores `.claude/worktrees/`. With `--runtime codex` only `.gitignore` changes.

`init --telegram` needs consent. Existing [config](config.md) reports missing keys without overwriting.
Write a `'` inside a value as `'\''`.
