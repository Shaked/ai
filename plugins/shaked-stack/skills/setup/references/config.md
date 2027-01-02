# `.claude/stack.json`

`stack-config.py init` and `set` write UTF-8. Never store secrets or environment names.

- Strings include `repo` (owner/name), `ownerLogin`, `ownerName` and `footer` (possibly empty).
- `roles` maps poll, child, validator, planner, consult and design to `{tier, effort, fallback}`.
- `tiers` requires both `claude` and `codex` per tier. Role and tier values allow letters, digits and hyphens.
- `telegram` defaults to `{"enabled": false}`. `init --telegram` enables it.
- `members` lists optional selections from `stack.json`.
- `assistants` maps names to roles (poll, status, notify, audit).
- `stackVersion` maps members to versions.
- Optional `reply` supports positive integers `max_words`, `max_lines` and `hook: false` to disable.

See [defaults](model-roles.md). `check` prints `ok` or exits nonzero with `ERR:config <what>` per problem on stderr.
It rejects unknown keys, `allow...` keys, model IDs and secret-shaped values.
