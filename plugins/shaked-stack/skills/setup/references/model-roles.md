# Model roles

Skills name ROLES only: poll, child, validator, planner. The mapping role, tier, model lives in the host's `.claude/stack.json`.

| Role | Tier | Used by |
| - | - | - |
| poll | small | dispatcher poll agent and status reads |
| child | medium | task executor that pushes and never merges |
| validator | high | review of the exact head, and anything with SQL, auth, security, data deletion or design |
| planner | planner | read-only plans and the dispatcher itself |

## Tiers

| Tier | Claude Code | Codex |
| - | - | - |
| small | haiku | Luna |
| medium | sonnet | Terra |
| high | opus | Sol |
| planner | fable | inherit-parent (UNVERIFIED: no verified Codex model) |

Codex names are as the owner confirmed; anything else is `inherit-parent` until the owner fills it in.

Passing a model to a launch: dispatcher-board actions.md, Model for a launch.

The host's own written model rule wins over this file.
