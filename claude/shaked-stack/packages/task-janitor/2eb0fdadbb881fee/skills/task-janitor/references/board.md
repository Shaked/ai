# Status board

`/status` prints every work item on one page in the `status-board` template: ticket, PR and checks, Claude session and state, whether the
owner is needed, the next step and who does it. `status-board.mjs` is read-only, offline and deterministic; it reuses the pass 2 matching.
Claude Code only (it needs the session dump).

1. `node $JANITOR/janitor.mjs fetch > snapshot.json`, and `sessions.json` as in [pass 2](pass2.md), step 1.
2. `node $JANITOR/status-board.mjs need sessions.json snapshot.json` lists the comments (every open issue that has any) and PRs to read. Save
   `comments.json` (each comment with its `html_url`) and `pulls.json` as in pass 2.
3. `node $JANITOR/status-board.mjs board sessions.json snapshot.json --comments comments.json --pulls pulls.json --since <last board>`.
   Without `--since`, Done keeps the last 24 hours. Read the time of the last board on the standing issue titled "Status board".

Groups, first match wins: Needs you, Stuck, Running, Waiting for CI or review, Done since the last board, Held (`held` or `parked`).
Epics and trackers (`dispatch`, `janitor`, `tracker`, and the `manualTestsIssue`) are one line each. A session with no issue that asks
for a decision is a Needs you row. A working session that holds two open issues is flagged.

Owner needed is `yes` only by these rules, on an open issue (agent comments end with a Claude Code footer):

| Rule | When | Answered when |
|---|---|---|
| `question` | An agent comment whose first line ends with `?`, or whose `## TL;DR` starts with "One question for you" | A later comment by the owner without the footer (not a collaborator), or a later decision record ("Owner decision", "Dispatcher ... default") naming its id or one of its replies |
| `label` | The label `owner`, without `parked` | The label is removed |
| `handoff` | The last HANDOFF has a `## Blocked on you` that is not "Nothing" | A later owner comment without the footer, or a later decision record naming one of its replies |
| `needs-action` | A matched session, updated in the last 3 days and not completed or working, has a `needs_action` that asks: decide, choose, approve, your call, which option, pick one | The session moves on |

The exact words are the first code span under the comment's `What you need to do`, or after "reply". Manual tests (`## N. title` in the
`manualTestsIssue` and its agent comments, with no later owner comment naming the title) are optional: they never count as Needs you.
