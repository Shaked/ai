## Model and effort for a launch

Start every child, validator and planner with `python3 -I <skill dir>/scripts/launch.py <role> <issue>` and pass the model, effort and prompt it prints. Tier: config `models`, else `.claude/stack.json`.

- A child on its `fallback` tier needs `--after <n>` (the same step failed twice: `BLOCKED` or an IDLE replacement; write `try <n>` in the State cell) or `--consult <comment url>`; the script logs which.
- Refused: the next lower tier; say so in the board row. Codex (`--runtime codex`): pass a model or effort only if the agent tool lists that exact name.

Attach the repositories launch.py prints. Send fixes and decisions only as FIX:/DECISION: comments; a message carries only the link.
