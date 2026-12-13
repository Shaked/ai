# Model roles

Skills name ROLES only. `.claude/stack.json` maps roles to tiers and efforts, and tiers to models.

| Role | Tier | Effort |
| - | - | - |
| poll | small | low |
| child | small; medium after the same step fails twice | high |
| validator | high | high |
| planner | high | high |
| consult | high | high |
| design | design | high |

| Tier | Claude Code | Codex |
| - | - | - |
| small | haiku | Luna |
| medium | sonnet | Terra |
| high | opus | Sol |
| design | fable | Sol until the owner names one |

Efforts: `low`, `medium`, `high`, `xhigh`, `max`.

Codex: pass a model or effort only if the agent tool lists that exact name; otherwise run on the parent model and say so. Never pass a Claude alias to Codex or the reverse.
