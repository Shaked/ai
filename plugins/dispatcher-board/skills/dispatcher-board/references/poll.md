# Poll

`scripts/poll.sh` is read-only (GET calls only). It reads the board-state block, compares it with GitHub and prints one line per change. It prints nothing when nothing changed; the poll agent then replies `NONE`.

## Output grammar

| Line | Meaning |
|---|---|
| `ERR:no-state` | The board has no state block. |
| `ERR:config <key>` | Config file missing (`file`), a required key missing, a key unknown or starting with `allow`, or a key it could not parse (`acceptedRed`, `botAllowed`, `botPrefix` not a string). |
| `ERR:gh <path>` | A GET failed, so the output may be incomplete. Act on no `DONE`, `GREEN` or `FILL` line that turn; tell the owner if it repeats on the next poll. |
| `ID:<comment id>` | A new instruction comment. |
| `NEW:<issue>` | An open issue the board does not know. |
| `BLOCKED:<issue>` | A running item got the owner label. |
| `DONE:<issue>:pr<n>` | The pull request merged. |
| `CLOSED:<issue>:pr<n>` | The pull request closed unmerged. |
| `GREEN:<issue>:pr<n>:<sha>:reviewed` | All checks green; a validator report exists on that exact sha. |
| `GREEN:<issue>:pr<n>:<sha>:needs-review` | All checks green; no report on that sha. |
| `RED:<issue>:pr<n>:<sha>` | A check failed. |
| `IDLE:<issue>:no-pr` or `IDLE:<issue>:pr<n>` | No change for 180 minutes. |
| `UNHOLD:<issue>` | A held item's date or dependencies are met. |
| `DUE:<issue>` | A queued item's veto window ended. |
| `FILL:<n>` | Free slots, capped by the daily cap. |
| `PICK slot <n>: #<issue>` | Printed by the picker: start this issue in the slot. |
| `EMPTY slot <n>: <reason>` | Printed by the picker: nothing to start in the slot. |

Only checks listed in `acceptedRed` count as ok when red (default: none). A bare name accepts any finished red of that check. `{name, conclusion}` accepts only that conclusion. A check that is still running is never ok, so the PR stays off GREEN until it finishes.

## Board-state block

A one-line marker in the board body, `<!-- board-state {...} -->`. Example:

```
<!-- board-state {"last_id": 5120, "stop": false, "max": 5, "daily_cap": 10, "day": "2026-12-11", "started_today": 2, "known": [7, 12, 31], "running": [{"issue": 31, "branch": "task-31", "session": "<session id>", "model": "sonnet", "started": "2026-12-11T08:00:00Z", "reviewed_sha": "abc123"}], "held": [{"issue": 12, "not_before": "2027-01-15", "deps": [31]}], "queued": [{"issue": 44, "not_before": "2026-12-12T08:00:00Z"}], "merged_pending_handoff": [30]} -->
```

`reviewed_sha` is optional. `not_before` and `deps` on held items are optional.

## Step-2 short-circuit

- `NONE` ends the turn in one line.
- `FILL:<n>` alone, with nothing queued or ready, and only `EMPTY` lines from the picker: answer in one line and end, once the empty-slot question was already asked.
- Any other line is acted on as [actions.md](actions.md) says.

## Picker hook

The poll runs `picker.command` once, inside `poll.sh`, and only when it prints `FILL`. The picker prints `PICK slot <n>: #<issue>` or `EMPTY slot <n>: <reason>`. Start a child for each `PICK`. An `EMPTY` leaves the slot free and is not an error.
