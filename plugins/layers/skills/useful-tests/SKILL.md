---
name: useful-tests
description: >
  Use when adding, changing, debugging, reviewing or cleaning up tests, including regression coverage for bug fixes,
  feature work, snapshots and .in/.out cases. Apply pstack’s testing principle. Catch brittle assertions,
  duplicate coverage and checks that still pass when the code breaks.
---

# Which tests earn their place?

Protect behavior, invariants and explicit contracts. Follow project rules, including protected cases.
Start every review or change here. Read pstack's `principle-test-behavior-not-implementation` SKILL.md and follow it.
Only for explicit TDD, work one failing case at a time. Read mattpocock-skills's `tdd` SKILL.md for that workflow.
If a dependency is missing, report it. Use the checks below within host rules.

## Before writing

Read requirements and existing coverage.

1. Which realistic bug would this catch?
2. Which harmless change should pass?
3. Which failure would other checks miss?
4. Does the case reach the responsible code and observe its result?

Skip redundant cases. Keep different levels when they catch different failures.

## Choose what to assert

- Exercise real code. Check returned data, rendered behavior, stored state, access decisions, exceptions
  or side effects. Name each case for its outcome.
- Consider boundaries, invalid input, denied access, duplicates and partial failures.
- Derive expectations independently. Avoid copying application formulas, datasets or implementation details.
  Exercise your integration instead of repeating framework checks.
  Exact values make good controlled examples. A copy of a changing default goes stale.
- When checking that the app follows configuration, use the authoritative setting. When checking a rule,
  control the setting and exercise both sides of the boundary. Verify that the intended path still runs.
- Let incidental wording, translations, styles, versions and code structure change. After a library upgrade,
  build and exercise the affected interaction. If a page promises the installed version, check the rendered
  value against the release manifest.
- Keep precise checks for documented requirements, including static ones. A public schema, database constraint,
  accessibility rule or forbidden import can matter. Prefer checking the artifact over searching source for a phrase.

## Prove it can fail

- Use minimal, isolated fixtures. Control time, randomness and external services. Mock only outside the part
  under scrutiny. A mock returning its configured response proves nothing about the application.
- For denied access, create a real record and prove its owner can read it. Then try another user.
  A nonexistent ID could return the expected 404 even with access checks disabled.
- Require a nonempty result before checking every item when matches are expected. Fail if an expected
  exception never occurs. Keep required assertions outside optional branches. Check the assertion arguments.
  Use assertions that run in optimized builds. Await asynchronous work and verify its outcome.
- Where practical, try both edits locally. A harmless change passes. A reproduced bug fails for the right
  reason. Restore temporary changes.

## With layers

Put state and actions in `.in`. Define `.out` from the plan before execution. Include promised outcomes and
relevant effects, including forbidden writes. Match `.actual` exactly against those observations across layers.
Preserve full output for strict contracts. Change expectations only with the plan. Never regenerate expected files just to pass.
Use ordinary inline examples where separate files add nothing.

## Review existing tests in three passes

Stay within scope. Reviews report findings only. For a full audit, inventory all suites and flag unread files.
Record before and after results for removals. Follow local rules for requested PRs and independent reviews.

1. Map assertions to risks. Check history, investigate failures and identify protected cases.
2. Keep unique coverage. Rewrite brittle or ineffective checks. Consolidate duplicates and name the surviving
   case. Remove only when permitted and no meaningful coverage is lost.
3. Revisit each risk. Verify the remaining checks detect it. Report gaps and uncertain removals.

## Run the checks

After edits, verify the actual result. Read pstack's `principle-prove-it-works` SKILL.md and follow it.
Follow project conventions. Verify discovery and execution in the right runtime. Flag skipped, commented or
unused cases. Keep cases order-independent. Use disposable data. Never run destructive checks in production.
Run affected suites and expand for shared changes. Report checks and gaps. Never weaken failing checks to pass.
