# Shaked Stack

[Shaked Stack](../../plugins/shaked-stack/skills/setup/SKILL.md) is a bundle with a `setup` skill. It lists the member plugins, writes the stack and board configs, labels, the role-to-model rule, `.claude/settings.json` and, for a deployed app, the observability page in the host repository, and does nothing until the owner asks. `setup audit` reports the owner's repeats, blocked children and pointless prompts, read-only. Required members: `templated-responses`, `observability` and `artifact-style`.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install shaked-stack@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add shaked-stack@shaked-plugins
```

## GitHub notifications

What the stack causes, and what setup avoids:

- **Pull requests under the owner's account.** Child sessions open PRs with `gh api -X POST repos/<repo>/pulls`, and the owner is the author. GitHub notifies an author of each review and comment on their own PR.
- **Codex review bot.** When automatic Codex review is on, the bot posts a review summary on every pull request, so each one notifies the owner. This is the likely cause of the unexpected updates (not confirmed; the owner can check the footer of one notification email). Open for the owner: turn off automatic Codex review for these repositories, or keep it and mute.
- **Example workflows.** `notify-labels.yml` and `notify-dispatch.yml` call the reusable `owner-updates-needs-you.yml` and `owner-updates-send.yml` in Shaked/ai, pinned by tag. `notify-labels.yml` runs when the owner adds the needs-you label, holds no secret, and starts `notify-dispatch.yml` on the default branch. `notify-dispatch.yml` sends, and can read the two Telegram values from a 1Password vault. Whether GitHub notifies the account that started a failed run is not checked here.
- **Setup** writes no assignee, review request or @mention for the owner. It does not subscribe anyone; GitHub's author rule above still applies.
- Task issues that sessions open under the owner's account also subscribe the owner as author. Setup cannot change that.
