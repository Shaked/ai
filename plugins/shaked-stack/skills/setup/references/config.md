# `.claude/stack.json`

Written into the host repository by `stack-config.py init`. These keys and no others (plus the optional `reply`):

| Key | Meaning |
| - | - |
| repo | host repository, `owner/name` (string) |
| ownerLogin | owner's login (string) |
| ownerName | owner's display name (string) |
| footer | optional line for posts, may be empty (string) |
| roles | role to `{tier, effort, fallback}`: poll, child, validator, planner, consult, design |
| tiers | tier to `{claude, codex}`; both keys are required |
| telegram | `{"enabled": false}`; `init --telegram` writes `{"enabled": true}` |
| reply | optional: `max_words` (positive int, default 120) and `max_lines` (positive int, default 3), read by `reply_lint.py` |

Role defaults, tiers and model names: [model-roles.md](model-roles.md). `init` never writes a secret or an env name. Files are UTF-8.

`check` prints each problem to stderr as `ERR:config <what>`, prints `ok` on success and exits non-zero on any problem. It refuses:

- unknown keys, and any key at any depth starting with `allow`
- a `reply` key that is not a dict of positive ints `max_words` and `max_lines`
- a role with an unknown key, a missing `tier`/`effort`, or an unknown `effort`
- a tier missing `claude` or `codex`
- a model name shaped like a model id or a secret, and a secret-shaped value in `telegram`
- a non-string `repo`, `ownerLogin`, `ownerName` or `footer`
- a file that is unreadable, binary or not JSON (one line, `ERR:config unreadable`)

Role and tier values are letters, digits and hyphens.
