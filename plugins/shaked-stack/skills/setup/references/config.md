# `.claude/stack.json`

Written into the host repository by `stack-config.py init`. These keys and no others:

| Key | Meaning |
| - | - |
| repo | host repository, `owner/name` |
| ownerLogin | owner's login |
| ownerName | owner's display name |
| footer | optional line for posts, may be empty |
| roles | role to tier |
| tiers | tier to `{claude, codex}` |
| telegram | `{"enabled": false}` by default |

Defaults: poll=small, child=medium, validator=high, planner=planner. Tier values are in [model-roles.md](model-roles.md). Use `inherit-parent` where Codex has no name.

```json
{
  "repo": "<owner>/<repo>",
  "ownerLogin": "<login>",
  "ownerName": "<name>",
  "footer": "",
  "roles": {"poll": "small", "child": "medium", "validator": "high", "planner": "planner"},
  "tiers": {
    "small": {"claude": "haiku", "codex": "Luna"},
    "medium": {"claude": "sonnet", "codex": "Terra"},
    "high": {"claude": "opus", "codex": "Sol"},
    "planner": {"claude": "fable", "codex": "inherit-parent"}
  },
  "telegram": {"enabled": false}
}
```

`check` refuses unknown keys, any key at any depth starting with `allow`, and a role pointing to a missing tier. Role and tier values are letters, digits and hyphens.
