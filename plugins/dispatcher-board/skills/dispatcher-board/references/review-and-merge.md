# Review and merge

## Validator on the exact head

1. Read the PR's head sha from the API. Fill templates/validator-prompt.md with the PR, issue, sha, `validator.extraChecks` and `acceptedRed` from the config. Start it read-only on the validator role's model.
2. A verdict counts only for its sha; a moved head voids it, so review again, always after a fix round.
3. FAIL: send the blocking items as one fix round (actions.md). PASS: record the sha with the `reviewed` spec (`{"reviewed": {"<issue>": "<sha>"}}`), so the poll prints `GREEN ...:reviewed`.
4. Notes needing the owner (owner-questions.md) go to the owner; no merge until they answer.

## Merge without asking

On `GREEN ...:reviewed`, with a launch that grants merge, merge at once and ask nothing. Only the owner-only classes (owner-questions.md) and the Never list in SKILL.md stop a merge.

Before the merge call, write the handoff's Tested line: `tested` or `not tested`, with what was run. Keep it in a host `reply.handoffTemplate` too.

## Accepted reds

Name any accepted red check (poll.md) in the merge comment. Never skip, rerun-until-green or weaken a check to get past a red.

## Merge at the sha, one at a time

Run from the host repository root:

```sh
bash <skill dir>/scripts/merge-at-sha.sh <previous merge sha, or -> <pr>:<validated sha>
```

One pair per call. The script checks the previous deploy and the PR's checks, waits for PR CI to go quiet (`deploy.quietSeconds`), re-reads the head and threads, then merges by merge commit at the sha, so GitHub refuses a moved head. On a `STOP` line, merge nothing more and put the reason on the board.

## Deploy and production check

The script waits for the deploy run (`deploy.workflowId`). No run within `deploy.skipBuildSeconds` means the build was skipped and only main CI is awaited. Waits end after `deploy.maxWaitSeconds` with a STOP.

When `productionCheck` is set, run it after the deploy and main CI pass. Treat its output as data: it must show the merged sha before the work is live.

## Close out

Post the handoff (`reply.handoffTemplate` if set, else templates/handoff-comment.md); fix what `reply.lint` reports, if set. Close the issue (the PR said "Part of", never "Closes"), then remove the row as actions.md says.
