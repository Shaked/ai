---
description: Run the task janitor (issues, and Claude sessions matched with issues), post the summary on the reports issue, and apply only the allowed fixes.
argument-hint: "[notes]"
disable-model-invocation: true
---

Run the janitor. Apply the task-janitor skill: pass 1, pass 2, then "Both passes" (`references/janitor.md`). `JANITOR` is its `scripts` folder.

1. Snapshot and sessions: `janitor.mjs fetch`, then dump every page of `list_sessions` into `sessions.json`. Say how many sessions and pages you read.
2. Read the comments and PR checks the scripts ask for. Save `comments.json` and `pulls.json` in your scratchpad.
3. Reports: `janitor.mjs report`, then `session-janitor.mjs findings`.
4. Apply only the allowed fixes of the skill's "Act on the report". Before you close an issue for `done-open`, read its last HANDOFF yourself and check its PR is merged.
   For a duplicate pair, pass 2's `duplicate-issue` finding wins; when it says `dispatcher`, close nothing. Write each fix you checked in `applied.json`.
5. `session-janitor.mjs report ... --applied applied.json --pass1 pass1.txt > summary.md`. Run the host's reply lint on it if there is one.
6. Post `summary.md` and any extra parts, each with the Claude Code footer, on `reportIssue`. Not set: print the summary and post nothing.

Never delete anything, never archive a session that is not completed, never close unfinished work, never print a secret or a session token.
Do not resume or message sessions: list them for the dispatcher. On Codex there are no session tools: run pass 1 only and say so. $ARGUMENTS
