# Check

Run `python3 -I '<skill dir>/scripts/stack-config.py' check`.
Then the doctor in the ai-deps checkout: `"${XDG_DATA_HOME:-$HOME/.local/share}/ai-deps/ai-deps" doctor --runtime claude` (Codex: `--runtime codex`).
No checkout: `claude plugin list`, `codex plugin list`.
Then the same script with `requires` (add `--root '<folder>'` for each other folder the dependency tool installs into; Codex: also `--installed` and the owner's names, `name` or `set:name`).
Then [`setup defaults`](defaults.md); deployed app: the `observability` skill's Check.
Report one line per member: installed, version, loaded (skills in this session's list).
Then `ok` or the `ERR:config` lines, files written, what the owner must still do.
`behind` line: run `update`.
For `ERR:requires missing <names>`, print the `install` or `source` of the entry that names it.
`ERR:members`: run `update` (`permissions`: [permissions.md](permissions.md)).
Then `agents-md` (`--path` default `AGENTS.md`): report `words` and `repeats` lines. For repeats, show `--trim` as a diff and write `AGENTS.md` only on the owner's yes in this turn.
