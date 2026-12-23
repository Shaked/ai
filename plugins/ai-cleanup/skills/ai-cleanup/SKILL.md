---
name: ai-cleanup
description: >
  Find and remove the clutter coding agents leave in a repository: dead code, needless comments, duplicated helpers, finished plans,
  and docs or agent rules that no longer match the code. Opens one small pull request. Use for an AI cleanup, by hand or weekly.
---

# AI cleanup

One run ends in one small pull request, or in one line: nothing to change.
A run never changes what the software does. The host's own rules win. Same on Claude Code and Codex.
Files only: issues and sessions belong to `task-janitor`.

## 1. Start

1. Work from the latest commit of the default branch.
2. If a pull request titled `chore: AI cleanup ...` is open, stop and report its link.
3. The last merged one's merge commit is the starting point. With none, check the whole repository.
   Take its "Next run" items first, and prove each again.
4. Whatever open issues and pull requests still need is off limits.

## 2. Find

Check code in files changed since the starting point. Check all docs: they go stale when other files change.
A tool's output is leads, not a verdict.

| Clutter | How to find it |
|---|---|
| Dead code | An unused-code tool, run with and without the tests: a name only its own tests use is dead. |
| Calls to missing files | Paths in code, scripts, workflows and docs that `git ls-files` does not have. |
| Needless comments | They restate the code, tell a change's history, or hold old code. |
| Duplicated helpers | Two functions with the same job. Keep the one with more callers. |
| Needless guards | A check for a state that the types or the only caller rule out. |
| Finished plans and reviews | Their work shipped: check the code and merged pull requests. |
| Stale docs and agent rules | Commands, paths, file lists and limits the code contradicts; one rule written twice. |

## 3. Prove

No proof, no change: list the item under "Left for you".

- **Dead code:** search the whole repository for the name, also as a string, in config, workflows and docs. Rule out framework
  entry points, decorators, protocol methods, reflection and interfaces other repositories import.
- **A comment:** the code says the same without it. Keep every comment that gives a reason, a limit, a link or a warning.
- **A guard:** name what makes it unreachable. Keep every check on outside input, auth, money or stored data.
- **A doc line:** name the file and line that contradicts it. If the doc is right and the code is wrong, that is a bug: report it.
- **A plan or review:** each open item is done, tracked in an issue, or listed under "Left for you".

## 4. Change

- Delete before you rewrite. Add no abstraction, dependency or new file.
- Remove dead code with the tests that only cover it. If one also checks live code, keep that part. Lower no coverage or lint limit.
- Never touch secrets, dependency pins, lock files, migrations, deploy or CI config, generated files, changelog history,
  feature flags in use, or stored data.
- Stay at about 10 items and 400 changed lines, not counting whole-file deletions and tests removed with their code.
- One commit per kind of clutter, so each reverts alone.

## 5. Check

Run the host's full checks. If a removal breaks one, restore that item and say so.
Then review the diff as if to refuse it.

## 6. Report

Open one pull request titled `chore: AI cleanup <YYYY-MM-DD>`. The body has:

- **Removed or fixed:** one line per item, with its proof.
- **Left for you:** items that need a decision, each with one question.
- **Next run:** proven items that did not fit.
- **Checks:** the commands you ran and their results.

Never merge it, even on a schedule, unless the owner said in writing that cleanup runs may merge.

## Weekly

Use the product's scheduled tasks.
When the same clutter shows up in three runs, propose one lint rule or check that stops it at the source.
