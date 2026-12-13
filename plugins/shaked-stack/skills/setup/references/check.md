# Check

Run `python3 -I '<skill dir>/scripts/stack-config.py' check`, then the same with `requires` (add `--root '<folder>'` for each folder the dependency tool installs into; Codex: also `--installed` and the owner's names, `name` or `set:name`).
Report: members found, files written, `ok` or the `ERR:` lines, the owner's next steps. For `ERR:requires missing <names>` print each `install` or `source` of its plugin entry.
