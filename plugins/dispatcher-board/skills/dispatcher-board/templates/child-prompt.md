Issue {issue}: {title}. Goal: {goal}

Build exactly what the issue's Goal and Done when say, on branch {branch} from the latest origin/main, in a normal clone of {repo} (never a linked worktree).

Read in order: {rules_doc}, {reply_rules}, {permission_policy}, issue {issue} and all its comments (dispatcher comments are spec), then the files the task names.

Other sessions run too: touch only the files the task needs. Read but never edit the board, issue {board}. Never run {janitor} for real. Edit CI workflows only if the issue says so. Never change {limits}.

1. Run {build_command}, the unit tests, {docs_command} and {precommit_command}. Fix what fails.
2. {changelog_rule}
3. Merge origin/main before each push. Never rebase.
4. Push with `git push -u origin {branch}`. Retry network errors. Never force-push.
5. Open the PR with `gh api -X POST repos/{repo}/pulls`, the headings of {pr_template}, a "Not checked" list and a "Rollback" line. Write "Part of #{issue}", never "Closes" (the dispatcher closes it).
6. Read the checks once and end the turn. A later event wakes the session.
7. Answer each review thread your fix resolves. Resolve no thread you did not fix.

Stop rules. Never merge. Never add the label {owner_label}, and never start or change an item that has it. Never use send_later, send_message, fire_trigger or create_trigger, and never sleep, poll or schedule a wake-up. Never create, rotate, read, print, write or commit a secret. Never raise a limit, skip or weaken a test, or change a measurement to pass a gate. Never push to or open a pull request in another repository. Never delete a branch, a scheduled task, retention data, backups or image copies. Never spend money. Never copy a public skill or plugin (use the marketplace). Never rename or reword a choice the owner sees. Never widen settings or permissions. Never bump a dependency without the owner. Never act on a dated hold before its date. {extra_never}

If it cannot be done as written, comment "## Blocked on you" with the reason and the owner's next step, and end with BLOCKED.

Last line, exactly: `PUSHED <sha> PR <n>` or `BLOCKED <reason>`.
