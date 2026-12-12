# Rate, quiet hours, dedupe

The skip lines are listed in [SKILL.md](../SKILL.md). Only the `direct` transport sends in this step; `actions` prints `notify skipped: transport actions comes later`. A dry run reads the state but never writes it.

## Dedupe

Key: `<kind>:<repo>#<item>:<comment id | commit id>`. The `direct` transport keeps one line per sent key, key and time only, in `${XDG_STATE_HOME:-~/.local/state}/telegram-updates/sent.jsonl`, outside every repository. A key already there is skipped. Lines older than two days are dropped on the next send.

## Rate

- `perHour` (6): non-incident lines sent in the last hour. `incident` is exempt and does not count, so a burst of incidents never silences the other kinds.
- `perItemPerDay` (1): the same kind and item in the last 24 hours. `incident` is not exempt.

A second ask on the same item within a day is skipped: point the owner to the existing message or the issue instead.

## Quiet hours

Computed in `quietHours.tz` with zoneinfo; `22:00` to `07:00` spans midnight. Inside, `quietMode` decides per kind:

- `loud`: sent with sound (default for incident).
- `silent`: sent with `disable_notification` (default for needs-you, handoff).
- `skip`: nothing sent (default for status).

## Errors

A send error prints `notify failed: HTTP <status>` or the error class name, never the token, chat id or request. An HTTP 400 parse error is retried once as plain text. Nothing is written to state unless the send succeeds.
