# Delivery rules

A dry run reads state without writing it. See [SKILL.md](../SKILL.md) for skip lines.

## Needs-you

Only an owner label event starts the check. Another actor never counts as announced. After `settleSeconds`, `needs_you.py` reads GitHub via GET only. A newer label cancels the waiting job.

Skip in order.

1. `closed`, `label removed` or `parked` according to the configured labels.
2. `no open ask`. Use the newest qualifying request. See [one-line requests](#one-line-requests). With the Claude Code footer, accept a nonempty “Blocked on you” section, a TL;DR starting “N questions for you” or a first-line question. PR bodies can start with “Owner decision”.
3. `not owner-only`. The consult role handles everything except secrets, login, spending, data deletion or product behaviour.
4. `answered`. An owner reply or an agent's decision record clears the request. With an owner configured, only that owner and apps can write agent comments. Any `[bot]` login is trusted as an author: do not add a workflow that posts comments quoting user text.
5. `already announced`. An earlier label settled while the request stayed open, labelled and unanswered. A label run that was skipped for rate or quiet hours still counts as announced; a new ask sends again.

Bad flags print `skip bad input`; a bad config or a failed or too-long read prints `skip could not read the item` (nothing sent).

Otherwise print `send <ask>` (120 characters maximum). Never print API errors or credentials. Handoffs use the newest agent comment's TL;DR or first summary after any prefix and action list, capped at 200 characters.

## One-line requests

The configured owner can post one plain action of up to 120 characters. The standard Claude Code footer is optional.

```text
OWNER ASK: Confirm the checkout wording.
```

Reject bots, quotes, additional lines, repeated markers and invisible characters. Keep personal data and credentials out. The same decision and deduplication rules apply.

## Duplicate messages

Use `<kind>:<repo>#<item>:<comment id | commit id>`.

- Direct keeps sent keys and times for two days in `${XDG_STATE_HOME:-~/.local/state}/telegram-updates/sent.jsonl`.
- Actions checks successful runs with the same name in the same workflow over two days, including earlier attempts. Unreadable history prints `notify skipped: could not read runs`.

Repeats print `notify skipped: duplicate`.

## Limits

Successful Actions runs count even when nothing was sent.

- `perHour` excludes incidents. It is counted per workflow file, so the two example workflows together can send up to twice `perHour`.
- `perItemPerDay` covers each kind and item over 24 hours, including incidents. With `actions`, `needs-you` is exempt because the announcement check handles repeats.

During `quietHours` in the configured zone, use [quietMode](config.md) to send normally, silence notifications or skip. Retry a Telegram HTTP 400 parse error once as plain text. Record only successful sends.
