# Pass 1: issues

1. Snapshot: `node $JANITOR/janitor.mjs fetch > snapshot.json`. It holds open and closed issues, merged and open pull requests, and two
   lists of open issues with a comment that contains `RELEASE` or `CLAIM`. It has no comment bodies.
2. Comments: the first report names the issues whose comments are not loaded. Read each with REST, 100 per page, and save
   `comments.json`: an object from issue number to `[{ "user", "author_association", "created_at", "html_url", "body" }]`.
   `gh api --paginate "repos/<repo>/issues/<n>/comments?per_page=100" --jq '.[] | {user: .user.login, author_association, created_at, html_url, body}' | jq -s .`
   Load the held and owner issues too. With `replyLint` set the report lints the newest 10 HANDOFF comments, so load recent task issues.
3. Report: `node $JANITOR/janitor.mjs report snapshot.json --comments comments.json [--today YYYY-MM-DD] [--stale-days 14]`.

The report ends with a valid order of the open tasks (dependencies first), in a code block.

| Section | Finding |
|---|---|
| Shipped but open | The last HANDOFF ends with ` - done` and has `RELEASE`; or a merged PR says `Closes`, `Fixes`, `Resolves` or `Implements #n`. Only HANDOFFs by the owner, a member or a collaborator count |
| Duplicates and overlap | Same title; near-same title; same task id in one epic; a rare file, route or table named by tasks of two epics |
| Dependencies | A `Depends on` number that is a PR, missing, or closed as not planned; a task id named without its number; a clause `Goes before #n` or `Before #n` with no matching line on `#n`; a claimed task with an open dependency; cycles |
| Stale and orphaned | No activity for 14 days; a task with no parent; a CLAIM heartbeat older than 3 hours with no RELEASE; `held` or `owner` with no owner question |
| Limits | An epic with 90 or more of its 100 sub-issues |
| Labels | No label; sub-issues and no `epic` label; the body says `held` but the label is gone |
| Reply style | A HANDOFF that breaks the host's reply rules, or an issue labelled `reply-style-fail` (only when `replyLint` is set) |

## Post the report

Pass 1 alone: comment on the task issue that asked for the run, in the shape of the host's reply template (`templated-responses`):
what the owner must do first, then the fixes you applied (each with its issue link and "checked"), then the script output behind a
`<details>` block. List what is left for the dispatcher and the owner. Run the host's reply lint on the text if it has one.
