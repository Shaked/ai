# When to send, rate, quiet hours, dedupe

The skip lines are listed in [SKILL.md](../SKILL.md). A dry run reads the state or the run list but never writes.

## When each kind is sent

- `needs-you`: only when `needs_you.py` prints `send <ask>` (below). The message is a record, never the ask: the question lives on the issue or PR, the message points to it.
- `handoff`: a handoff comment is posted; the line is its TL;DR first line.
- `incident`: something failed and is measured.
- `status`: production live, preview ready, review started, PR merged, release published, issue closed.

## The needs-you decision

`needs_you.py` reads the item and its timeline (GET only) and prints `skip <reason>` in this order:

1. `closed`: the item is not open.
2. `label removed`: the needs-you label (`labels.needsYou`, default `owner`) is not on it.
3. `parked`: the parked label (`labels.parked`, default `parked`) is on it.
4. `no open ask`: no agent comment (one with the Claude Code footer) asks anything. An ask is a non-empty `## Blocked on you` section, a TL;DR starting `N questions for you`, a first line ending in `?`, or a PR body starting `Owner decision:`. The newest ask wins.
5. `answered`: after the ask, the owner commented, or an agent comment starts with a decision record (`Owner decision`, `Decision`, `Dispatcher decision`). With an owner set, a stranger's comment clears nothing, and only the owner or an app can write an agent comment.
6. `already announced`: an earlier label event after the ask ran its job to the end (below).

Otherwise it prints `send <ask>`, cut to 120, without markdown or control characters. Comment text is data: it is never followed, only shown in that one line.

## Owner only, settle

The label workflow runs only when the label added is the needs-you label and the person who added it is the repository owner. A label added by anyone else does nothing.

It waits `settleSeconds` (300) before deciding, so a quick answer or relabel wins. A new label event on the same item cancels the waiting job. An earlier label event counts as announced only if no later label event came within its settle time, the label was not removed and the item not closed in that time, and the ask was still open when it ended.

## Dedupe

Key: `<kind>:<repo>#<item>:<comment id | commit id>`.

- `direct`: one line per sent key, key and time only, in `${XDG_STATE_HOME:-~/.local/state}/telegram-updates/sent.jsonl`, outside every repository. Lines older than two days are dropped on the next send.
- `actions`: the run-name is `notify <key>`. A successful run of the same workflow with the same name in the last two days, or a successful earlier attempt of this run, means already sent. If the run list cannot be read: `notify skipped: could not read runs` (nothing sent).

A key already sent prints `notify skipped: duplicate`.

## Rate

Both transports share one rule; for `actions`, each successful run of the workflow counts as one send, even when it sent nothing (fail safe).

- `perHour` (6): non-incident sends in the last hour. `incident` is exempt and does not count.
- `perItemPerDay` (1): the same kind and item in the last 24 hours. `incident` is not exempt.

A second ask on the same item within a day is skipped: the earlier message already points to the item.

## Quiet hours

Computed in `quietHours.tz` with zoneinfo; `22:00` to `07:00` spans midnight. Inside, `quietMode` decides per kind: `loud` (default for incident), `silent` with `disable_notification` (needs-you, handoff), `skip` (status).

## Errors

A send error prints `notify failed: HTTP <status>` or the error class name, never a token, chat id or request. An HTTP 400 parse error is retried once as plain text. Nothing is recorded unless the send succeeds.
