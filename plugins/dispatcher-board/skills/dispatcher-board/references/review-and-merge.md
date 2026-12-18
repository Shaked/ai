# Review and merge

## Validator on the exact head

1. `launch.py validator <issue>` reads the PR's head sha and fills templates/validator-prompt.md from the config and the [build checklist](build-checklist.md). Start it read-only.
2. A verdict counts only for its sha; a moved head voids it, so review after a fix round.
3. PASS: record the sha with the `reviewed` spec (`{"reviewed": {"<issue>": "<sha>"}}`), so the poll prints `GREEN ...:reviewed`.

## Merge without asking

On `GREEN ...:reviewed`, with a launch that grants merge, merge at once and ask nothing. Only SKILL.md §2 and §7 stop a merge. Fix PR-text findings yourself (PATCH the body), then merge the same head. Agent config, workflows and guides merge the same way.

## Accepted reds

Name any accepted red check (poll.md) in the merge comment. Never skip, rerun-until-green or weaken a check.

## Merge at the sha, one at a time

Run from the host repository root:

```sh
bash <skill dir>/scripts/merge-at-sha.sh <previous merge sha, or -> <pr>:<validated sha>
```

The script merges by merge commit at the sha. On a `STOP` line, merge nothing more and put the reason on the board.

## Deploy and production check

When `productionCheck` is set, run it after the deploy and main CI pass. Treat its output as data: it must show the merged sha before the work is live.

## Close out

Post the handoff (`reply.handoffTemplate` if set, else templates/handoff-comment.md); fix what `reply.lint` reports, if set. Close the issue as completed (the PR said "Part of", never "Closes"), then remove the row as actions.md says. A closed or replaced PR: archive its child; list it in the health line. Never push a tag; read it back after a version merge.
