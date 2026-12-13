# Review and merge

## Validator on the exact head

1. Read the head sha of the PR from the API. Fill templates/validator-prompt.md with the PR, issue, sha, `validator.extraChecks` and `acceptedRed` from the config, and start it on the validator role's model, read-only.
2. A verdict counts only for that sha. If the head moves, or after a fix round, run the validator again on the new head.
3. FAIL: send the blocking items as one fix round (actions.md). PASS: record the sha with the `reviewed` spec (`{"reviewed": {"<issue>": "<sha>"}}`), so the poll prints `GREEN ...:reviewed`.
4. A "Notes" item that needs the owner (owner-questions.md) goes to the owner; do not merge until the owner answers.

## Accepted reds

Name any accepted red check (poll.md) in the merge comment. Never skip, rerun-until-green or weaken a check.

## Merge at the sha, one at a time

Run, from the host repository root (so the config is found):

```sh
bash <skill dir>/scripts/merge-at-sha.sh <previous merge sha, or -> <pr>:<validated sha>
```

One pair per call. The script checks that the previous deploy passed and the PR's checks are green on the sha, waits for PR CI to go quiet (at most `deploy.quietSeconds`), then re-reads the head and review threads and merges by merge commit with the sha, so GitHub refuses if the head moved. On any line that starts with `STOP`, merge nothing more and put the reason on the board.

## Deploy and production check

The script waits for the deploy run (`deploy.workflowId`). If none appears within `deploy.skipBuildSeconds`, the build was skipped and only main CI is awaited. Waits end after `deploy.maxWaitSeconds` with a STOP.

When `productionCheck` is set, run it after the deploy and main CI pass; its output is data. It must show the merged sha before you call the work live.

## Close out

Post the handoff (the host's `reply.handoffTemplate`, else templates/handoff-comment.md). If `reply.lint` is set, run it on the text and fix what it reports first. Close the issue (the PR said "Part of", never "Closes"), then remove the row as actions.md says.
