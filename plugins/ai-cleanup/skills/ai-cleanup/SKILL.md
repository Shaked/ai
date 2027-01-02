---
name: ai-cleanup
description: >
  Coordinate repository cleanup or mixed cleanup requests covering code, tests and documentation.
  Find dead code, brittle checks and stale docs. Follow existing schedules only. Reviews report findings.
---

# AI cleanup

Host rules govern scope, schedules, protected files and permission to publish. Preserve behavior.
Reviews report findings only. Stay within the requested scope. Leave issue and session cleanup to `task-janitor`.
Leave `AGENTS.md` and `CLAUDE.md` unchanged. When the request covers only tests, docs or both, use the relevant skills below and stop there.

- Tests use `shaked-stack:useful-tests` (standalone `layers:useful-tests`) including pstack’s testing principle.
- Technical docs use `shaked-stack:clean-docs` including technical-writing, unslop and Humanizer.
- Read humanizer's `humanizer` SKILL.md for personal prose.

Read each dependency once. Name missing skills. Defer unverified removals.

## 1. Start

1. Start from the default branch tip. Stop and link any open `chore: AI cleanup ...` pull request.
2. Since the last merged cleanup, recheck its "Next run" items first. Without one, inspect the whole repo.
3. Protect everything open issues or pull requests need.

## 2. Find

Check changed files and docs in scope. Treat tool output as leads.

| Clutter | How to find it |
|---|---|
| Weak tests | Apply `useful-tests`. If missing, report it and defer removals. |
| Dead code | Run unused-code tools with and without tests. Investigate differences. |
| Calls to missing files | Check referenced paths against `git ls-files`. |
| Needless comments | They restate the code, tell a change's history, or hold old code. |
| Duplicated helpers | Look for equivalent behavior and check every caller. |
| Needless guards | Types or callers rule out the state. |
| Finished plans and reviews | Verify shipment in code and merged pull requests. |
| Stale docs and agent rules | Check commands, paths, limits and repeated rules. |

## 3. Prove

Leave unproven items for review.

- **Assertion:** identify the risk and prove the remaining checks cover it. Preserve explicit contracts and protected tests.
- **Dead code:** search the whole repository for the name, also as a string, in config, workflows and docs. Rule out framework
  entry points, decorators, protocol methods, reflection and interfaces other repositories import.
- **A comment:** the code says the same without it. Keep every comment that gives a reason, a limit, a link or a warning.
- **A guard:** name what makes it unreachable. Keep every check on outside input, auth, money or stored data.
- **Docs:** cite contradictory code. Report bugs when the docs are correct.
- **A plan or review:** each open item is done, tracked in an issue, or listed under "Left for you".

## 4. Change

- Read pstack's `principle-subtract-before-you-add` SKILL.md and follow it. Add no abstraction, dependency or file.
- For prose edits, apply the matching skills above. Preserve facts, fixtures and public strings.
- Remove tests exclusive to deleted code. Keep checks of live paths. Preserve coverage and lint limits.
- Leave secrets, pins, lock files, migrations, deploy and CI config, generated files, changelogs,
  active flags and stored data unchanged.
- Limit changes to about 10 items and 400 lines, excluding whole-file deletions and tests removed with their code.
- One commit per kind of clutter, so each reverts alone.

## 5. Check

Read pstack's `principle-prove-it-works` SKILL.md. Run the host's full checks.
If a removal breaks one, restore that item and say so.
Then review the diff as if to refuse it.

## 6. Report

If authorized and changed, open one `chore: AI cleanup <YYYY-MM-DD>` pull request. Otherwise report locally.

- **Removed or fixed:** one line per item, with its proof.
- **Left for you:** items that need a decision, each with one question.
- **Next run:** proven items that did not fit.
- **Checks:** the commands you ran and their results.

Merge only with written owner permission for cleanup runs.
After three recurrences, propose a preventive check.
