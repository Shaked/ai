# Model roles

Skills name ROLES only: poll, child, validator, planner. Never a model. The mapping role, tier, model lives in the host's `.claude/stack.json`.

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

Codex names are as confirmed by the owner. Anything else for Codex is `inherit-parent` until the owner fills it in.

## Claude Code

Pass the alias as the `model` of the session or agent call. If the tool refuses an alias, use the next lower tier and say so.

## Codex

Pass a model only if the current agent tool lists exactly that name. Otherwise run on the parent model and say so. Never pass a Claude alias to Codex or the reverse.

The host's own written model rule wins over this file.
