# `.claude/stack.json`

Written by `stack-config.py init`. These keys and no others:

| Key | Meaning |
| - | - |
| repo | host repository, `owner/name` (string) |
| ownerLogin | owner's login (string) |
| ownerName | owner's display name (string) |
| footer | optional line for posts, may be empty (string) |
| roles | role to `{tier, effort, fallback}`: poll, child, validator, planner, consult, design |
| tiers | tier to `{claude, codex}`; both keys are required |
| telegram | `{"enabled": false}`; `init --telegram` writes `{"enabled": true}` |
| reply | optional `max_words`, `max_lines` (positive ints), `hook` (false: off) |

Defaults: [model-roles.md](model-roles.md). `init` never writes a secret or an env name. UTF-8.

`check` prints each problem to stderr as `ERR:config <what>` (or `ok`) and exits non-zero. It refuses unknown keys, any
key at any depth starting with `allow`, a role or tier with an unknown or missing key, or an unknown `effort`, a model
name shaped like a model id or a secret, a secret-shaped value in `telegram`, a non-string `repo`, `ownerLogin`,
`ownerName` or `footer`, and an unreadable, binary or non-JSON file (`ERR:config unreadable`).

Role and tier values are letters, digits and hyphens.
