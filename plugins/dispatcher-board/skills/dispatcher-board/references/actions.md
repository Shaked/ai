# Actions for each poll line

Handle lines in order. Write every board change with `python3 -I <skill dir>/scripts/board-edit.py <spec> <cur> <new>`. When a Settings line changes, set the matching state key (`max`, `stop`, `stuck_minutes` for STUCK_MINUTES, `digest_minutes` for DIGEST_MINUTES) in the same edit.

| Line | Meaning: action |
|---|---|
| `ERR:config <key>`, `ERR:no-state` | Config missing (`file`), a key missing, unknown, `allow...` or unparsable, or no valid state block. Do nothing else; tell the owner. |
| `ERR:gh <path>` | A read failed. Act on no `DONE`, `GREEN` or `FILL`. Tell the owner if it repeats. |
| `ERR:moved <name>` | Stop; tell the owner the new name (`?`: unknown) and to start a dispatcher there. |
| `ID:<id>` | Owner comment newer than `last_id`: apply it; set `last_id` to the highest id. |
| `NEW:<issue>` | Open issue not in `known`: add it. Unless in `trackers`, `ideas` or `neverPick`, list it as waiting in Priority. Never start it unasked. |
| `BLOCKED:<issue>` | A running item has `labels.owner`: set its State cell `parked`, tell the owner once, do not restart until the owner answers. |
| `DONE:<issue>:pr<n>` | PR merged. Production check, handoff, close the issue, archive the session, then remove the row with `finished`. |
| `CLOSED:<issue>:pr<n>` | PR closed unmerged. Remove the row and stop the session. Do not close the issue. |
| `GREEN:<issue>:pr<n>:<sha>:needs-review` | Checks green; `reviewed_sha` is not `<sha>`. Start the validator on exactly `<sha>`: `launch.py validator <issue> --sha <sha>`. |
| `GREEN:<issue>:pr<n>:<sha>:reviewed` | Checks green; PASS recorded for `<sha>`. Merge at `<sha>`. |
| `RED:<issue>:pr<n>:<sha>` | A check outside `acceptedRed` failed. Send the failing names as a fix round. |
| `IDLE:<issue>:no-pr` or `:pr<n>` | No push or PR update for `stuck_minutes` (default 30). Verify any reported push. Act now: nudge, restart on the same branch, or ask consult to re-scope; report it once, with what was done; skip it while the session reports working. |
| `UNHOLD:<issue>` | Held date passed and `deps` (or `Held:` links) closed: `held_remove`, drop `labels.held`, add to Priority. |
| `UNREADABLE:<issue>:<ref>` | Say so once on the issue; append it to `unreadable`. |
| `DUE:<issue>` | Veto window ended. Carry out the decision, `queued_remove`, say what was done. |
| `DIGEST:<issues>` | Unreported finished items, at most once per `digest_minutes` (default 60): one digest, then `reported_add` them. |
| `DEPS:<issue>:<n,...>` | Waits on `n`: never started or picked. |
| `STACK:behind <n>` | `set` `last_stack_check` to now; file "Update the stack to `<version>`" (installed shaked-stack version) unless that title is already open. |
| `FILL:<n>` | Up to `n` free slots: `PICK` lines first, else Priority items not held, parked, in `neverPick` or before `notBefore`. Never two sessions on one item, branch or file set. Add `started_add`. Nothing startable: say so in the health line. |

## Fix rounds

A FAIL or `RED` sends its `must` items, with any `should` or `nit` it can fix too, to the same session as one round. Count it in `fix_rounds` (`{"<issue>": n}`, written whole with `set`). After `MAX_FIX_ROUNDS` (default 1), consult decides that turn: re-scope, split, or the medium tier takes over. Other findings go to the week's review-notes issue.

## DECISION with veto

For a choice the owner may want to stop (start, park, reorder): post templates/decision-comment.md and `queued_add` the issue, `not_before` = now + `VETO_HOURS`. An owner comment `VETO <issue>` cancels it (`queued_remove`). Never for an owner question (owner-questions.md).

## Launch

[Launch](launch.md).

## Telegram record

- `label`: Telegram records the ask, never replaces it: ask with the question tool first, then add `labels.owner`; the host workflow sends. Add it at no other time.
- `workflow`: dispatch `notify-dispatch.yml` per owner-updates SKILL.md, "In GitHub Actions".
- Refused or failed: write "Telegram: not sent" in the health line and go on. Never retry in a loop, ask for a wider token, or touch a secret. A child session never sends.
