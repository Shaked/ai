# Actions for each poll line

Handle lines in the order printed. Write every board change with `python3 -I <skill dir>/scripts/board-edit.py <spec> <cur> <new>`. When a Settings line changes, set the matching state key (`max`, `stop`, `daily_cap`) in the same edit.

| Line | Meaning: action |
|---|---|
| `ERR:config <key>` | Config missing (`file`), or a key missing, unknown, `allow...` or unparsable. Do nothing else; tell the owner. |
| `ERR:no-state` | No valid state block. Do nothing else; tell the owner. |
| `ERR:gh <path>` | A read failed. Act on no `DONE`, `GREEN` or `FILL`. Tell the owner if it repeats. |
| `ID:<id>` | Owner comment newer than `last_id`. Apply it. Set `last_id` to the highest id. |
| `NEW:<issue>` | Open issue not in `known`: add it. Unless in `trackers`, `ideas` or `neverPick`, list it as waiting in Priority. Never start it unasked. |
| `BLOCKED:<issue>` | A running item has `labels.owner`: set its State cell `parked`, tell the owner once, do not restart until the owner answers. |
| `DONE:<issue>:pr<n>` | PR merged. Production check, handoff, close the issue, then remove the row. |
| `CLOSED:<issue>:pr<n>` | PR closed unmerged. Remove the row and stop the session. Do not close the issue. |
| `GREEN:<issue>:pr<n>:<sha>:needs-review` | Checks green; `reviewed_sha` is not `<sha>`. Start the validator on exactly `<sha>`. |
| `GREEN:<issue>:pr<n>:<sha>:reviewed` | Checks green; PASS recorded for `<sha>`. Merge at `<sha>`. |
| `RED:<issue>:pr<n>:<sha>` | A check outside `acceptedRed` failed. Send the failing names as a fix round. |
| `IDLE:<issue>:no-pr` or `:pr<n>` | No push or PR update for 180 minutes. Not `nudged`: nudge and set `nudged`. Already `nudged`: replace the session on the same branch with the child prompt. |
| `UNHOLD:<issue>` | Held date passed and `deps` closed. `held_remove`, add it to Priority. |
| `DUE:<issue>` | Veto window ended. Carry out the decision, `queued_remove`, say what was done. |
| `FILL:<n>` | Up to `n` free slots under `max` and `daily_cap`: `PICK` lines first, else Priority items not held, parked, in `neverPick` or before `notBefore`. Never two sessions on one item, branch or file set. Add `started_add`. |

## Fix rounds

A validator FAIL or `RED` sends the blocking items to the same session as one round. Count them in `fix_rounds` (`{"<issue>": n}`, written whole with `set`). After `MAX_FIX_ROUNDS`, post "## Blocked on you" and park it.

## DECISION with veto

For a choice the owner may want to stop (start, park, reorder, risky merge): post templates/decision-comment.md and `queued_add` the issue, `not_before` = now + `VETO_HOURS`. An owner comment `VETO <issue>` cancels it (`queued_remove`). Never for an owner question (owner-questions.md).

## Model and effort for a launch

The tier is config `models`, else the role's tier in `.claude/stack.json`; the tier gives the model, the role the effort.

- Claude Code: pass `model` and `effort` to the call that starts the role. If refused, use the next lower tier and say so in the board row.
- Child fallback: after the same step fails twice (BLOCKED or an IDLE replacement), start the next child on the fallback tier at the same effort. Count attempts in the board row State.
- Codex: read `.agents/stack-models.md`; pass a model or effort only if the agent tool lists that exact name, else run on the parent model and say so. Never mix Claude and Codex names.

The board row and every handoff name the role, tier and model that ran.

## Telegram record

- `label`: Telegram records the ask, never replaces it: ask with the question tool first, then add `labels.owner`; the host label workflow sends. Add it at no other time.
- `workflow`: for handoff, incident and status run `gh api -X POST repos/<repo>/actions/workflows/notify-dispatch.yml/dispatches -f ref=<default branch> -f 'inputs[kind]=<kind>' -f 'inputs[item]=<number>'`; kind is one of those, item a whole number. Never pass message text.
- Refused or failed: write "Telegram: not sent" in the health line and go on. Never retry in a loop, ask for a wider token, or touch a secret. A child session never sends.
