# Poll

`scripts/poll.sh` makes GET calls only and prints one line per change, nothing when nothing changed. [actions.md](actions.md) lists every line.

## Board-state block

One line in the board body:

```
<!-- board-state {"last_id": 5120, "stop": false, "max": 5, "daily_cap": 10, "day": "2026-12-11", "started_today": 2, "known": [7, 12, 31], "running": [{"issue": 31, "branch": "task-31", "session": "<session id>", "model": "<model>", "started": "2026-12-11T08:00:00Z", "reviewed_sha": "abc123"}], "held": [{"issue": 12, "not_before": "2027-01-15", "deps": [31]}], "queued": [{"issue": 44, "not_before": "2026-12-12T08:00:00Z"}], "fix_rounds": {"31": 1}} -->
```

`reviewed_sha`, `not_before` and `deps` are optional. `GREEN ...:reviewed` means `reviewed_sha` in the state block equals this sha.

## acceptedRed

Only checks in `acceptedRed` count as ok when red (default: none). A bare name accepts any finished red of that check; `{name, conclusion}` accepts only that conclusion. Only the newest run of each check name counts (a check name means app plus name). A running check is never ok, so the PR stays off GREEN until it finishes.

## Picker

`poll.sh` runs `picker.command` once, only when it prints `FILL`. Kept lines are `PICK slot <n>: #<issue>` (start it) and `EMPTY slot <n>: <reason>` (leave the slot free; not an error).
