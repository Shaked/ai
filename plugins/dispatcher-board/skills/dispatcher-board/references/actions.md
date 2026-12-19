# Poll line actions

Handle lines in order. Write every board change with `python3 -I <skill dir>/scripts/board-edit.py <spec> <cur> <new>`. Running now: list_sessions, naming children on a pending prompt.

| Line | Meaning: action |
|---|---|
| `ERR:config <key>`, `ERR:no-state`, `ERR:public-tracker <name>` | Config missing (`file`), a key missing, unknown, `allow...` or unparsable, no valid state block, or a public tracker. Do nothing else; tell the owner. |
| `ERR:gh <path>` | A failed repository read prints no FILL or READY; a failed owner-comment or open-list read ends the poll. Tell the owner on repeat. A failed read of one running row blocks only that row. |
| `ERR:moved <name>` | Stop; tell the owner the new name (`?`: unknown) and to start a dispatcher there. |
| `ID:<id>` | Owner comment newer than `last_id`: apply it; set `last_id` to the highest id. |
| `NEW:<issue>` | Open issue not in `known`: add it. Unless in `trackers`, `ideas` or `neverPick`, list it in Priority. FILL starts it only with `labels.task` and no `DEPS` line. |
| `BLOCKED:<issue>` | A running item has `labels.owner`: `remove` its row, list it in Needs you, restart after the answer. |
| `DONE:<issue>:pr<n>` | PR merged. Production check, handoff, close the issue, archive the session, then remove the row with `finished`. |
| `CLOSED:<issue>:pr<n>` | PR closed unmerged. Remove the row, stop the session, leave the issue open. |
| `GREEN:<issue>:pr<n>:<sha>:needs-review` | Checks green; `<sha>` not reviewed or started. Start the validator on exactly `<sha>`: `launch.py validator <issue> --sha <sha>`, then `set` `review_started` (whole map). |
| `GREEN:<issue>:pr<n>:<sha>:reviewed` | Checks green; PASS recorded for `<sha>`. Merge at `<sha>`. |
| `RED:<issue>:pr<n>:<sha>` | A check outside `acceptedRed` failed. Send the failing names as a fix round. |
| `PUSHED:<issue>:pr<n>:<sha>` | `review_started[<issue>]` is not `<sha>`: validator as GREEN, then `set` `review_started` (whole map). |
| `IDLE:<issue>:no-pr` or `:pr<n>` | No push or PR update for `stuck_minutes` (default 30). Verify any push; nudge, restart on the same branch, or ask consult to re-scope; report once. Skip while the session reports working. |
| `UNHOLD:<issue>` | `held_remove`, drop `labels.held`, add to Priority. |
| `UNREADABLE:<issue>:<ref>` | Say so once on the issue; append to `unreadable`. |
| `DUE:<issue>` | Veto window ended. Carry out the decision, `queued_remove`, say what was done. |
| `OVERDUE:<issue>:<what>` | Top of Priority; re-run or consult; then `wait_remove`. |
| `GAP:<min>` | Health line: no poll for `<min>` minutes. |
| `DIGEST:<issues>` | Unreported finished items: one digest, then `reported_add` them. |
| `DEPS:<issue>:<n,...>` | Waits on `n`: never started or picked. |
| `NOGATE:<n>` | Unlinked held label or unnumbered gate: consult names blocker or unholds. |
| `STACK:behind <n>` | `set` `last_stack_check` to now; file "Update the stack to `<version>`" (installed shaked-stack version) unless already open. |
| `FILL:<n>` | Start `n` sessions this turn: `PICK` lines, then `READY` items not before `notBefore`, then Backlog. No day count, review, merge, owner answer or veto holds a start. Never two sessions on one item, branch or file set. |
| `READY:<n>` | After `FILL`: a startable task, in order. |

## Fix rounds

A FAIL or `RED` sends its `must` items, with any `should` or `nit` it can fix, to the same session as one round. Count it in `fix_rounds`, written whole with `set`. After `MAX_FIX_ROUNDS` (default 1), consult decides that turn: re-scope, split, or the medium tier takes over. Other findings go to the week's review-notes issue.

## DECISION (park, reorder)

For a choice the owner may stop: post templates/decision-comment.md and `queued_add` the issue, `not_before` = now + `VETO_HOURS`. An owner comment `VETO <issue>` cancels it (`queued_remove`). Never for an owner question (owner-questions.md). `VETO <issue>` on a running item stops it.

## Backlog

Fewer `READY` than `FILL`: label `task` on open issues with a Done when line that no other rule excludes, and start them. Still short: consult files the next tasks from the Priority epic and open coverage-report issues, each labelled `task`, started this turn. A slot stays empty only with consult's reason in the health line.

## Launch

[Launch](launch.md).
