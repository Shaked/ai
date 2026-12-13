# Check

Run `python3 -I '<skill dir>/scripts/stack-config.py' check`.
Then the doctor in the ai-deps checkout: `"${XDG_DATA_HOME:-$HOME/.local/share}/ai-deps/ai-deps" doctor --runtime claude` (Codex: `--runtime codex`). It prints `<runtime>: <name>@shaked-ai-deps: enabled (<version>)`, `missing or disabled` or `wrong version (<version>)`, and exits 1 on a miss. No checkout: `claude plugin list` or `codex plugin list`.
Report one line per member: installed, version, loaded (its skills are in this session's list).
Then `ok` or the `ERR:config` lines, files written, and what the owner must still do.
