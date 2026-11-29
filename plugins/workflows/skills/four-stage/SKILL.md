---
name: four-stage
description: Run four-stage planning, review, execution, and validation when the user requests this workflow.
---

# Four Stage

Use this workflow when the user requests it.

## Model routing

Use the user's choices for each stage's model and effort. Use the defaults below for choices the user leaves open. If the host cannot use a choice, use the closest available option and report what you used.

Keep all four stages in the current runtime. If model routing is unavailable, run four distinct passes in this session. Use separate reviewers when supported and report any loss of independence.

## 1. Plan

Default to Opus in Claude Code or Sol in Codex at high effort. Write the scope, approach, risks, and acceptance checks. Identify risks that call for a frontier validator.

## 2. Review the plan

Default to Sonnet in Claude Code or Terra in Codex at high effort. Give the reviewer the task, scope, plan, risks, and acceptance checks. Resolve material findings before edits begin. If material findings remain, report their impact and pause execution.

## 3. Execute

Default to the least costly model that can implement the plan reliably. Prefer the latest available Haiku or Luna that fits that tier. Default to high effort. The reviewed plan can set a lower default for mechanical work.

Give one writer the task, scope, and reviewed plan. Move to a more capable writer if the work requires stronger diagnosis. Record the checks actually run, their results, the diff, and each deviation. Return material changes to plan review before continuing.

## 4. Validate

Default to Sonnet or Terra at medium effort. If the plan identifies high risk or the result needs complex judgment, default to Opus or Sol at medium effort.

Validate a fixed snapshot, including in-scope untracked files. Use a fresh reviewer for each validation when supported. Give the reviewer the reviewed plan, snapshot, and observed check results. Apply the acceptance checks from the plan. Use a configured decision API for semantic judgments when available. If the result changes, capture a new snapshot and validate it again. Keep unresolved findings in the report.

## Decision APIs

At a handoff or during validation, use a decision API to answer a narrow question that requires judgment. Prefer a configured Jev route unless the user selects another provider. Use a configured and approved route and send only the minimum authorized evidence. See the [decision API glossary](references/decision-apis.md).

Use deterministic checks to establish facts they can verify. Keep the plan checks, permissions, and review requirements in force. If the API is missing, fails, or gives an uncertain or conflicting result, continue with the available evidence and reviewer judgment. Report actual calls and any fallback.

## Report

Report the four stages, selected models and effort, actual checks, snapshot covered, diff and deviations, provider calls or degraded path, unresolved findings, and any lack of independent review.
