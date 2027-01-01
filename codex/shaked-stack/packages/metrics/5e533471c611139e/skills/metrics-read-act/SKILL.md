---
name: metrics-read-act
description: >-
  Read a metrics service summary in plain lines, find what is a problem and its one cause, open an issue with the
  numbers, report. Never changes a limit. Use when asked "is anything wrong?" or when a metrics alert arrives.
---

# Read and act on metrics

`<plugin dir>` is two folders above this file.

## 0. Before you start
1. Run `python3 -I <plugin dir>/scripts/metrics-config.py` (same on Claude Code and Codex). It prints the four values
   from `.claude/metrics.json`. Use `repo` below. Exit 1: a value is missing, say which and stop.
2. You need the service's admin tools (`admin_metrics_summary`, `admin_metrics_events`) and the GitHub tools
   (`get_job_logs`, `actions_run_trigger`, `list_issues`, `issue_write`, `add_issue_comment`). Codex and cloud sessions
   without that MCP use `gh api` REST. A tool you lack is "not checked": say so and stop. Never read the admin API with a
   browser or a guessed token.

## 1. Read the summary ([line by line](references/summary.md))
Call `admin_metrics_summary` with `window: "24h"` and `repo`. Line 1 appears only when delivery events are over 7 hours
old or absent; the numbers below it are then not current. Start the workflow its link names, once, with
`actions_run_trigger` (`method: run_workflow`, `owner`, `repo` and `workflow_id` from the link, `ref` the default
branch). End your turn; read again when it has finished. Do not loop or sleep.
A quiet repository can keep line 1 after a good run: events carry the run's time, not the collection time.
If the run failed, open an issue with the run link. If it succeeded, list recent runs, merges and deploys: when newer ones
exist than the last event, the collector stored nothing, so open an issue with the run link. Otherwise note the quiet
period, open no issue, and assess Production and Database.

## 2. What counts as a problem

| Area | Problem when |
|---|---|
| Any area | its finding has `over: true` |
| Speed | the line says "Over since" |
| CI checks | at least 3 runs failed and the failed share is at least 10 points above last week's |
| Deploys | at least one production deploy failed |
| Production | at least one server error, or the slowest 5 % is at least twice last week's value |
| Database | 70 % of the limit or more (a full free database stops writes) |
| Events | the manual run failed, or it succeeded yet newer runs, merges or deploys exist than the last event |

These margins keep one flaky run from opening an issue; a project's agent rules may set others and win.
When nothing is a problem, report that with the time checked and stop; open no issue.

## 3. Find the cause
For each problem read `admin_metrics_events` for its area, and for a CI run only the failed step of its log.
Name exactly one cause with its evidence, from the fixed list and rules in
[references/cause.md](references/cause.md).

## 4. Act
- Check open issues (`list_issues`) for the same area. If one is open, add today's numbers as a comment
  (`add_issue_comment`); one issue per area.
- Otherwise open one issue with `issue_write` (`method: create`), written from `templates/finding-issue.md` and checked with
  `python3 -I <plugin dir>/scripts/finding-check.py <file>`. If reply templates are required, put the five sections under
  `## Details` as `###` headings; the check accepts both.
- Never change a limit, a margin or what is measured, and never skip, mute or quarantine a failing run, to make a number pass.
- Follow the project's agent rules (`AGENTS.md`) for who diagnoses and who fixes. Without them, stop at the issue.
- Only money, secrets and product decisions go to the owner: post `## Blocked on you` on the issue with the reason, keep
  working, and in a session the owner talks to ask in chat too. The dispatcher or the owner adds the owner label.

## 5. Report
Use the templated-responses plugin when installed (an incident when production has errors). Otherwise start with two
lines: what is wrong or "nothing is over its limit", then whether the owner must act. Mark each number "checked" (with
the time read) or "not checked".
