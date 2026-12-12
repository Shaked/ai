# Rate, quiet hours, dedupe

Checks run in this order; each skip prints one line and exits 0.

1. `enabled` false, or the kind off in `kinds`: `notify skipped: disabled`.
2. Quiet hours with `quietMode` `skip`: `notify skipped: quiet hours`.
3. Dedupe and rate (`direct` transport only): `notify skipped: duplicate` or `notify skipped: rate`.
4. No token or chat id in the named variables: `notify skipped: no Telegram secrets`.

`NOTIFY_DRY_RUN=1` runs steps 1 to 3 (reading state, never writing it), prints the text and stops before step 4.

## Dedupe

Key: `<kind>:<repo>#<item>:<comment id | commit id>`. The `direct` transport keeps one line per sent key, key and time only, in `${XDG_STATE_HOME:-~/.local/state}/telegram-updates/sent.jsonl`, outside every repository. A key already there is skipped. Lines older than two days are dropped on the next send.

## Rate

- `perHour` (6): sent lines in the last hour. `incident` is exempt.
- `perItemPerDay` (1): the same kind and item in the last 24 hours. `incident` is not exempt.

A second ask on the same item within a day is skipped: point the owner to the existing message or the issue instead.

## Quiet hours

Computed in `quietHours.tz` with zoneinfo; `22:00` to `07:00` spans midnight. Inside, `quietMode` decides per kind:

- `loud`: sent with sound (default for incident).
- `silent`: sent with `disable_notification` (default for needs-you, handoff).
- `skip`: nothing sent (default for status).

## Errors

A send error prints `notify failed: HTTP <status>` or the error class name, never the token, chat id or request. It exits 0 unless `NOTIFY_FAIL_ON_ERROR=1`. An HTTP 400 parse error is retried once as plain text. Nothing is written to state unless the send succeeds.
