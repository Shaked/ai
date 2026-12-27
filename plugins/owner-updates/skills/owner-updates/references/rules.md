# When to send, rate, quiet hours, dedupe

Skip lines: [SKILL.md](../SKILL.md). A dry run reads the state or run list, never writes.

## When each kind is sent

`needs-you` is sent only when `needs_you.py` prints `send <ask>`. A `handoff` line is the handoff comment's TL;DR line, else its first what-happened line.

## The needs-you decision

`needs_you.py` reads the item and its timeline (GET only) and prints `skip <reason>` in this order:

1. `closed`, `label removed` (the `labels.needsYou` label is gone) or `parked` (`labels.parked` is on it).
2. `no open ask` means there is no qualifying request. The configured owner may post a standalone [owner line](#one-line-requests). Agent comments with the Claude Code footer can also use a non-empty `## Blocked on you` section, a TL;DR starting `N questions for you`, a first line ending in `?`, or a PR body starting `Owner decision:`. The newest ask wins.
3. `not owner-only`: the ask names no owner-only class (secret or login, spending money, deleting data, product behaviour). Nothing is sent; the consult role (`roles.consult` in `.claude/stack.json`) decides.
4. `answered`: after the ask, the owner commented, or an agent comment starts with a decision record (`Owner decision`, `Decision`, `Dispatcher decision`). With an owner set, a stranger's comment clears nothing, and only the owner or an app can write an agent comment. Any `[bot]` login is trusted as an author: do not add a workflow that posts comments quoting user text.
5. `already announced`: an earlier label event after the ask ran its job to the end (below).

Bad flags print `skip bad input`; a bad config or a failed or too-long read prints `skip could not read the item` (nothing sent).

Otherwise it prints `send <ask>` (cut to 120).

## One-line requests

Post a single plain line as the configured repository owner. Example for a wording decision.

```text
OWNER ASK: Confirm the checkout wording.
```

The action can use up to 120 characters. The standard Claude Code footer is optional. The marker must occur once on its own line with just the action. A quoted line, bot, other user or missing owner cannot use this form. The usual decision classes, label, answers and deduplication still apply. Keep credentials, contact details, personal data and raw logs out of requests.

The reader makes GET requests only to the GitHub API. It normalizes and bounds text before matching. It skips a timeline that exceeds the page limit so it cannot overlook a later answer. Errors omit raw responses. The handoff reader uses the first summary line after an optional dispatcher prefix and action list. It ignores a details block or an empty section.

## Owner only, settle

The label workflow runs only when the owner adds the needs-you label. A label added by anyone else does nothing and never counts as announced.

It waits `settleSeconds` before deciding; a new label event cancels the waiting job. An earlier owner label event counts as announced only if no later one came within its settle time and the item stayed open, labelled and unanswered. A label run that was skipped for rate or quiet hours still counts as announced; a new ask sends again.

## Dedupe

Key: `<kind>:<repo>#<item>:<comment id | commit id>`.

- `direct`: one line per sent key, key and time only, in `${XDG_STATE_HOME:-~/.local/state}/telegram-updates/sent.jsonl`, outside every repository. Lines older than two days are dropped.
- `actions`: the run-name is `notify <key>`. A successful run of the same workflow with the same name in two days, or a successful earlier attempt of this run, means already sent. If the run list cannot be read: `notify skipped: could not read runs`.

A key already sent prints `notify skipped: duplicate`.

## Rate

For `actions`, each successful run counts as a send, even one that sent nothing (fail safe).

- `perHour`: non-incident sends in the last hour; `incident` is exempt. With `actions` it is counted per workflow file, so the two example workflows together can send up to twice `perHour`.
- `perItemPerDay`: the same kind and item in 24 hours; `incident` is not exempt. With `actions`, `needs-you` is exempt (a skipped label run would use it up); "already announced" stops its repeats.

## Quiet hours

Computed in `quietHours.tz` with zoneinfo. Inside, `quietMode` decides per kind: `loud`, `silent` (with `disable_notification`) or `skip`; defaults in [config.md](config.md).

## Errors

An HTTP 400 parse error is retried once as plain text. Nothing is recorded unless the send succeeds.
