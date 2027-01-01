# Both passes: `/janitor`

1. Pass 1 snapshot and comments ([pass 1](pass1.md)), then the pass 2 dump, `need`, `comments.json` and `pulls.json` ([pass 2](pass2.md)).
2. `node $JANITOR/janitor.mjs report snapshot.json --comments comments.json > pass1.txt` (default options, so the summary counts the same findings).
3. `node $JANITOR/session-janitor.mjs findings sessions.json snapshot.json --comments comments.json --pulls pulls.json`.
4. Apply only the allowed fixes of both passes. For a duplicate pair, pass 2's `duplicate-issue` finding wins over pass 1: when it says
   `dispatcher`, close nothing. For a `done-open` that is `allowed`, read the last HANDOFF yourself (done, RELEASE) and check that its PR is merged.
   Write each fix you applied and checked in `applied.json`: `[{ "issue": 101, "what": "closed as completed after reading its HANDOFF" }]`.
5. `node $JANITOR/session-janitor.mjs report sessions.json snapshot.json --comments comments.json --pulls pulls.json --applied applied.json --pass1 pass1.txt > summary.md`.
   If the host has a reply lint, run it on `summary.md`; it must pass. Each comment stays under 60 000 characters: when the summary is
   longer, the command first leaves pass 1 out, then moves table rows to `summary-2.md`, `summary-3.md` and so on (`--parts <prefix>` sets
   the name). stderr says how many comments there are and whether pass 1 was left out. Post the parts in order, then `pass1.txt` if left out.
6. Post it, with the Claude Code footer, on the `reportIssue` issue.

You never resume, message or archive a session: resuming, answering, nudging and archiving are the dispatcher's, and the summary
lists them under `Waiting for`. Never delete anything or close unfinished work.
