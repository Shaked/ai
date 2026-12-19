# Poll

`scripts/poll.sh` makes GET calls only and prints one line per change. [actions.md](actions.md) lists every line.

## Board-state block

Format: board-setup.md step 4; `reviewed_sha`, `not_before` and `deps` are optional.

## acceptedRed

Only checks in `acceptedRed` count as ok when red. A bare name accepts any finished red of that check; `{name, conclusion}` accepts only that conclusion. Only the newest run of each check name counts (a check name means app plus name). A running check is never ok (no GREEN until it finishes).

## Picker

`poll.sh` runs `picker.command` once, only on `FILL`. Kept lines are `PICK slot <n>: #<issue>` (start it) and `EMPTY slot <n>: <reason>` (leave the slot free; not an error).
