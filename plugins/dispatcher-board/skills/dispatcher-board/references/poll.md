# Poll

`scripts/poll.sh` makes GET calls only and prints one line per change. [actions.md](actions.md) lists every line.

## Board-state block

Format: board-setup.md step 4; `reviewed_sha`, `not_before` and `deps` are optional.

## acceptedRed

Only `acceptedRed` checks count as ok when red: a bare name accepts any finished red of that check; `{name, conclusion}` only that conclusion. Only the newest run of each check name counts (app plus name). A running check is never ok.

## Picker

`poll.sh` runs `picker.command` once, only on `FILL`. Kept: `PICK slot <n>: #<issue>` (start it) and `EMPTY slot <n>: <reason>` (slot stays free).
