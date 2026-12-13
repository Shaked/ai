# Restart the dispatcher from the board

Use this when the dispatcher session is new or lost its context; the board holds everything needed.

1. Read the config, then the board body. Parse the state block: `running`, `known`, `started_today`, `last_id`.
2. For each `running` entry, read its PR and branch through the API: still working, PR open, merged, closed or silent.
3. Remove rows for finished items (handed off or closed) as actions.md says; keep rows for sessions that still answer. A silent session is nudged once, then replaced on the same branch.
4. Run the poll from `last_id`. Apply any new owner instructions in order.
5. Start nothing new this turn except through FILL. Do not redo a decision, validator run or merge the board already records for the same sha.
6. Post one comment: what was found, what was changed, what waits for the owner.
