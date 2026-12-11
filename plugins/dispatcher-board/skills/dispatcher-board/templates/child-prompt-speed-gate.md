Issue {issue}: {title}. Goal: {goal}

This issue is about a speed gate that fails: {gate}. Do this one task and nothing else. Work on branch {branch}, started from the latest origin/main, in a normal clone of {repo}. Never commit from a linked worktree.

Start with a diagnosis. Before any change, post a comment on issue {issue} with the heading "## Diagnosis". Name the measured step, its time in the failing run and in {runs} recent passing runs on main, and whether the slowdown comes from the code or from the runner. Use the checks API and run logs only.
- If the cause is only runner variance (same code, slower or busier runner), change nothing, add a line saying so to the comment, post "## Blocked on you" with the step the owner must take, and end with BLOCKED.
- If the cause is in the code, fix that cause and go on.

Read first, in this order: {rules_doc}, {reply_rules}, {permission_policy}, the body of issue {issue} and every comment on it (dispatcher comments are part of the spec), then the files the task names.

Other sessions may work at the same time. Touch only the files the task needs. Read the board, issue {board}, but never edit it. Never run {janitor} for real. Do not edit CI workflow files unless the issue says so. Never raise a limit. Never raise {limits}, loosen the gate, skip or weaken a test, or change how the time is measured.

Build the fix.
1. Run {build_command}, the unit tests, {docs_command} and {precommit_command}. Fix what fails. Report the per-file durations you measured.
2. {changelog_rule}
3. Merge origin/main into the branch before each push. Never rebase.
4. Push with `git push -u origin {branch}`. Retry network errors. Never force-push.
5. Open the pull request with gh api REST (`gh api -X POST repos/{repo}/pulls`). Use the headings of {pr_template}. Put the diagnosis in the body. Add a "Not checked" list and a "Rollback" line. Write "Part of #{issue}" and never "Closes".
6. Read the checks once and end the turn.
7. Answer each review thread your fix resolves. Do not resolve a thread you did not fix.

Stop rules. Never merge. Never add the label {owner_label}. Never use send_later, send_message, fire_trigger or create_trigger. Never sleep, poll or schedule a wake-up. Never print, write or commit a secret. Never work in another repository. Never delete a branch. Never spend money. Never copy a public skill or plugin (use the marketplace). Never create, rotate, read or print a secret. Never delete retention data, backups or image copies. Never change names or the wording of owner-facing choices. Never start or change an item labelled {owner_label}. Never widen settings or permissions. Never bump a dependency without the owner. Never delete a scheduled task. Never act on a dated hold before its date. {extra_never}

The last line of your final message is exactly one of:
PUSHED <sha> PR <n>
BLOCKED <reason>
