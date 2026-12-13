# `.claude/stack.json`

Written into the host repository by `stack-config.py init`. These keys and no others:

| Key | Meaning |
| - | - |
| repo | host repository, `owner/name` (string) |
| ownerLogin | owner's login (string) |
| ownerName | owner's display name (string) |
| footer | optional line for posts, may be empty (string) |
| roles | role to tier: poll, child, validator, planner |
| tiers | tier to `{claude, codex}`; both keys are required |
| telegram | `{"enabled": false}`; `init --telegram` writes `{"enabled": true}` |

Role defaults, tiers and model names: [model-roles.md](model-roles.md). `init` never writes a secret or an env name.

`check` prints `ok`, or each problem to stderr as `ERR:config <what>` and exits non-zero. It refuses:

- unknown keys, and any key at any depth starting with `allow`
- a role pointing to a missing tier
- a tier missing `claude` or `codex`
- a model name shaped like a model id or a secret, a secret-shaped value in `telegram`, a non-string `repo`, `ownerLogin`, `ownerName` or `footer`
- a file that is unreadable, binary or not JSON (one line, `ERR:config unreadable`)

Role and tier values are letters, digits and hyphens.
