# Actions for each poll line

Handle lines in the order printed. Write every board change with `python3 -I <skill dir>/scripts/board-edit.py <spec> <cur> <new>`. When a Settings line changes, set the matching state key (`max`, `stop`, `daily_cap`) in the same edit.

| Line | Meaning: action |
|---|---|
| `ERR:config <key>` | Config missing (`file`), or a key missing, unknown, `allow...` or unparsable. Do nothing else; tell the owner. |
| `ERR:no-state` | No valid state block. Do nothing else; tell the owner. |
| `ERR:gh <path>` | A read failed; lines may be missing. Act on no `DONE`, `GREEN` or `FILL`. Tell the owner if it repeats next poll. |
| `ID:<id>` | Owner comment newer than `last_id`. Apply it. Set `last_id` to the highest id. |
| `NEW:<issue>` | Open issue not in `known`. Add it to `known`. Unless it is in `trackers`, `ideas` or `neverPick`, list it as waiting in Priority. Never start it unasked. |
| `BLOCKED:<issue>` | A running item has `labels.owner`. Set its State cell to `parked`, tell the owner once, do not restart it until the owner answers. |
| `DONE:<issue>:pr<n>` | PR merged. Production check, handoff, close the issue, then remove the row. |
| `CLOSED:<issue>:pr<n>` | PR closed unmerged. Remove the row and stop the session. Do not close the issue. |
| `GREEN:<issue>:pr<n>:<sha>:needs-review` | Checks green; `reviewed_sha` is not `<sha>`. Start the validator on exactly `<sha>`. |
| `GREEN:<issue>:pr<n>:<sha>:reviewed` | Checks green; PASS recorded for `<sha>`. Merge at `<sha>`. |
| `RED:<issue>:pr<n>:<sha>` | A check outside `acceptedRed` failed. Send the failing names as a fix round. |
| `IDLE:<issue>:no-pr` or `:pr<n>` | No push or PR update for 180 minutes. State cell not `nudged`: nudge, set it to `nudged`. Already `nudged`: replace the session on the same branch with the child prompt. |
| `UNHOLD:<issue>` | Held date passed and `deps` closed. `held_remove`, add it to Priority. |
| `DUE:<issue>` | Veto window ended. Carry out the decision, `queued_remove`, say what was done. |
| `FILL:<n>` | `n` slots free under `max` and `daily_cap`. Start up to `n`: `PICK` lines first, else Priority items not held, parked, in `neverPick` or before their `notBefore`. Never two sessions on one item, branch or file set. Add `started_add`. |

## Fix rounds

A validator FAIL or a `RED` sends the blocking items to the same session as one round. Keep counts in `fix_rounds` (`{"<issue>": n}`, written whole with `set`). After `MAX_FIX_ROUNDS`, post "## Blocked on you" on the issue and park it.

## DECISION with veto

For a choice the owner may want to stop (start, park, reorder, risky merge), post templates/decision-comment.md and `queued_add` the issue with `not_before` = now + `VETO_HOURS`. An owner comment `VETO <issue>` cancels it (`queued_remove`). Never use this for money, secrets, deletion or product behaviour: ask the owner.

## Model for a launch

Resolve the role's `models` value as config.md says.

- Claude Code child session: pass the resolved alias as `model` to the session-creating tool. Pass effort only when the owner asked for a level. If the tool refuses the alias, use the next lower tier and say so in the board row.
- Sub-agent (validator, poll): the same alias in the agent call's model field.
- Codex: read `.agents/stack-models.md`. Pass a model only if the agent tool lists exactly that name; otherwise run on the parent model and say so. Never pass a Claude alias to Codex or the reverse.

The board row Model and every handoff name the role and the model that really ran (`get_session` shows it).

## Telegram record

- `label`: Telegram is a record, never the ask: ask with the question tool first. After an ask comment, add `labels.owner` to the item; the host label workflow sends (telegram-updates plugin). Never otherwise.
- `workflow`: for handoff, incident and status run `gh api -X POST repos/<repo>/actions/workflows/notify-dispatch.yml/dispatches -f ref=<default branch> -f inputs[kind]=<kind> -f inputs[item]=<number>`; kind is one of those three, item a whole number. Never pass message text.
- Refused or failed: write "Telegram: not sent" in the health line and go on. Never retry in a loop, ask for a wider token, or touch a secret. A child session never sends.
