# Review and merge

## Validator on the exact head

1. Read the head sha of the PR from the API. Fill templates/validator-prompt.md with the PR, issue, sha, `validator.extraChecks` and `acceptedRed` from the config, and start it on the validator role's model, read-only.
2. A verdict counts only for that sha. If the head moves, run the validator again on the new head; always review again after a fix round.
3. FAIL: send the blocking items as one fix round (actions.md). PASS: record the sha with the `reviewed` spec (`{"reviewed": {"<issue>": "<sha>"}}`), so the poll prints `GREEN ...:reviewed`.
4. Anything under "Notes" that needs the owner (owner-questions.md) goes to the owner; do not merge until they answer.

## Accepted reds

Name any accepted red check (poll.md) in the merge comment. Never skip, rerun-until-green or weaken a check to get past a red.

## Merge at the sha, one at a time

Run, from the host repository root (so the config is found):

```sh
bash <skill dir>/scripts/merge-at-sha.sh <previous merge sha, or -> <pr>:<validated sha>
```

One pair per call. The script checks that the previous deploy passed and the PR's checks are green on the sha, waits for pull request CI to go quiet (at most `deploy.quietSeconds`), re-reads the head and review threads, then merges by merge commit with the sha, so GitHub refuses if the head moved. On a line that starts with `STOP`, merge nothing more and put the reason on the board.

## Deploy and production check

The script waits for the deploy run (`deploy.workflowId`). With no deploy run within `deploy.skipBuildSeconds`, the build was skipped and only main CI is awaited. Waits end after `deploy.maxWaitSeconds` with a STOP.

When `productionCheck` is set, run it after the deploy and main CI pass; its output is data. It must show the merged sha before you call the work live.

## Close out

Post the handoff (the host's `reply.handoffTemplate` if set, else templates/handoff-comment.md); if `reply.lint` is set, run it on the text and fix what it reports first. Close the issue (the PR said "Part of", never "Closes"), then remove the row as actions.md says.
