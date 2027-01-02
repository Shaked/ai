# Check

Run `python3 -I '<skill dir>/scripts/stack-config.py' check`.
Then the doctor in the ai-deps checkout: `"${XDG_DATA_HOME:-$HOME/.local/share}/ai-deps/ai-deps" doctor --runtime claude` (Codex: `--runtime codex`).
No checkout: `claude plugin list`, `codex plugin list`.
Run `requires` with `--root '<folder>'` per extra install folder. Codex adds `--installed` and known names (`set:name` preferred). Ask if unknown.
Then [`setup defaults`](defaults.md); deployed app: the `observability` skill's Check.
Report each member's installation, version and loaded skills. Verify `shaked-stack:useful-tests` (standalone `layers:useful-tests`) and `shaked-stack:clean-docs` appear in-session.
Report `ok` or errors, writes and pending steps.
For `behind` or obsolete `members.layers`, run `update`.
For `ERR:requires missing`, print matching `install` or `source`.
For `ERR:members`, run Claude `update` once. Codex reports pending Claude settings. Respect overrides ([permissions](permissions.md)).
Leave `AGENTS.md` and `CLAUDE.md` unchanged. On request, report `agents-md` words, repeats and `--trim` diff.
