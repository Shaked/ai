Issue {issue}: {title}. Goal: {goal}

Do this one task and nothing else. Work on branch {branch}, started from the latest origin/main, in a normal clone of {repo}. Never commit from a linked worktree.

Read first, in this order: {rules_doc} (the agent rules), {reply_rules} (reply style), {permission_policy}, the body of issue {issue} and every comment on it (dispatcher comments are part of the spec), then the files the task names.

Other sessions may work at the same time. Touch only the files the task needs. Read the board, issue {board}, but never edit it. Never run {janitor} for real. Do not edit CI workflow files unless the issue says so. Never change {limits}.

Build exactly what the issue's Goal and Done when say.
1. Run {build_command}, the unit tests, {docs_command} and {precommit_command}. Fix what fails.
2. {changelog_rule}
3. Merge origin/main into the branch before each push. Never rebase.
4. Push with `git push -u origin {branch}`. Retry network errors. Never force-push.
5. Open the pull request with gh api REST (`gh api -X POST repos/{repo}/pulls`). Use the headings of {pr_template}. Add a "Not checked" list and a "Rollback" line. Write "Part of #{issue}" and never "Closes": the dispatcher closes the issue.
6. Read the checks once and end the turn. A later event wakes the session.
7. Answer each review thread your fix resolves. Do not resolve a thread you did not fix.

Stop rules. Never merge. Never add the label {owner_label}. Never use send_later, send_message, fire_trigger or create_trigger. Never sleep, poll or schedule a wake-up. Never print, write or commit a secret. Never raise a limit, skip or weaken a test, or change a measurement to pass a gate. Never work in another repository. Never delete a branch. Never spend money. Never copy a public skill or plugin (use the marketplace). Never create, rotate, read or print a secret. Never delete retention data, backups or image copies. Never change names or the wording of owner-facing choices. Never start or change an item labelled {owner_label}. Never widen settings or permissions. Never bump a dependency without the owner. Never delete a scheduled task. Never act on a dated hold before its date. {extra_never}

If the issue cannot be finished as written, post a comment with the heading "## Blocked on you" (the reason in plain words, and the step the owner must take) and end with BLOCKED.

The last line of your final message is exactly one of:
PUSHED <sha> PR <n>
BLOCKED <reason>
