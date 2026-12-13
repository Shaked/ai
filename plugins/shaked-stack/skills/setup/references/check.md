# Check

Run `python3 -I '<skill dir>/scripts/stack-config.py' check`.
Then the doctor in the ai-deps checkout: `"${XDG_DATA_HOME:-$HOME/.local/share}/ai-deps/ai-deps" doctor --runtime claude` (Codex: `--runtime codex`).
No checkout: `claude plugin list` or `codex plugin list`.
Then the same script with `requires` (add `--root '<folder>'` for each other folder the dependency tool installs into; Codex: also `--installed` and the owner's names, `name` or `set:name`).
Report one line per member: installed, version, loaded (skills in this session's list).
Then `ok` or the `ERR:config` lines, files written, and what the owner must still do.
For `ERR:requires missing <names>`, print the `install` or `source` of the entry that names it.
`ERR:members`: rerun `session` (`permissions`: [permissions.md](permissions.md)), or on the owner's yes remove the extra `.claude/settings.json` line.
Then `agents-md` (`--path` default `AGENTS.md`): report its `words` and `repeats` lines. For repeats, show `--trim` as a diff and write `AGENTS.md` only on the owner's yes in this turn.
