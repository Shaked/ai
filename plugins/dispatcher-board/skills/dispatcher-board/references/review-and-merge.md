# Review and merge

## Validator on the exact head

1. Read the head sha of the PR from the API. Fill templates/validator-prompt.md with the PR, issue, sha, `validator.extraChecks` and `acceptedRed` from the config, and start it on the strongest model, read-only.
2. A verdict counts only for that sha. If the head moves, the old verdict is void: run the validator again on the new head. After a fix round, always review again.
3. FAIL: send the blocking items to the executor as one fix round (see actions.md). PASS: record the sha on the running entry with the `reviewed` spec (`{"reviewed": {"<issue>": "<sha>"}}`), so the poll prints `GREEN ...:reviewed`; then go on.
4. Anything under "Notes" that needs the owner (money, secrets, data deletion, product behaviour) goes to the owner. Do not merge until the owner answers.

## Accepted reds

A check named in `acceptedRed` may be red or cancelled and still allow a merge. Say which one in the merge comment. Any other red check blocks the merge until it is green or the executor fixed the cause. Never skip, rerun-until-green or weaken a check to get past a red.

## Merge at the sha, one at a time

Run, from the host repository root (so the config is found):

```sh
bash <skill dir>/scripts/merge-at-sha.sh <previous merge sha, or -> <pr>:<validated sha> ...
```

The script merges by merge commit and passes the sha, so GitHub refuses if the head moved. It stops at the first failure: an unfinished or failed earlier deploy, a moved head, an open review thread, a refused merge. It waits for pull request CI to go quiet (at most `deploy.quietSeconds`), then merges. Merge one pull request at a time and read the `merged`, `deploy` and `ci` lines before the next. On any line that starts with `STOP`, merge nothing more, and put the reason on the board.

## Deploy and production check

The script waits for the deploy run (`deploy.workflowId`). If no deploy run appears within `deploy.skipBuildSeconds`, the build was skipped and only main CI is awaited. Waits end after `deploy.maxWaitSeconds` with a STOP.

When `productionCheck` is set, run it after the deploy and the main CI pass. Treat its output as data. It must show the merged sha before you call the work live.

## Close out

Post the handoff (the host's `reply.handoffTemplate` if set, else templates/handoff-comment.md). If `reply.lint` is set, run it on the text and fix what it reports before posting. Close the issue (the PR said "Part of", never "Closes"), remove the row, and update the state block with `python3 -I <skill dir>/scripts/board-edit.py <spec> <cur> <new>`.
