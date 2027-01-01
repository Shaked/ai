# `.claude/stack.json`

Written by `stack-config.py init` and `set`. These keys:

| Key | Meaning |
| - | - |
| repo | host repository, `owner/name` (string) |
| ownerLogin | owner's login (string) |
| ownerName | owner's display name (string) |
| footer | optional line for posts, may be empty (string) |
| roles | role to `{tier, effort, fallback}`: poll, child, validator, planner, consult, design |
| tiers | tier to `{claude, codex}`; both keys are required |
| telegram | `{"enabled": false}`; `init --telegram` writes `{"enabled": true}` |
| members | optional members chosen, from the plugin's `stack.json` |
| assistants | name to roles: poll, status, notify, audit |
| stackVersion | version per member (object) |
| reply | optional `max_words`, `max_lines` (positive ints), `hook` (false: off) |

Defaults: [model-roles.md](model-roles.md). `init` never writes a secret or an env name. UTF-8.

`check` prints each problem to stderr as `ERR:config <what>` (or `ok`) and exits non-zero. It refuses unknown keys, `allow...` keys, model-id and secret-shaped values.

Role and tier values: letters, digits, hyphens.
