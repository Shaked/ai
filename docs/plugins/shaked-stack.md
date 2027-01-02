# Shaked Stack

[Shaked Stack](../../plugins/shaked-stack/skills/setup/SKILL.md) is a bundle with a `setup` skill. It lists the member plugins, writes the stack and board configs, labels, the role-to-model rule, `.claude/settings.json` and, for a deployed app, the observability page in the host repository, and does nothing until the owner asks. `setup audit` reports the owner's repeats, blocked children and pointless prompts, read-only. Every host needs `templated-responses`, `observability`, `artifact-style` and `layers`.

Use the [stack installer](../../README.md#install) for the bundled skills. The source marketplace also offers individual plugins.

## How skills work together

Describe the work in one prompt. Claude Code and Codex use the installed skill descriptions to decide which instructions to read.
The choice depends on the model and the session. Name a skill when you want to request it explicitly.
Neither runtime needs a new rule in `AGENTS.md` or `CLAUDE.md`.

| Example request | Entry point | Skills it uses |
| --- | --- | --- |
| Clean up this README. Cut the slogans. | [clean-docs](../../plugins/shaked-stack/skills/clean-docs/SKILL.md) | pstack’s `technical-writing` handles structure and calls for `unslop` to remove filler. Humanizer checks the voice. All three inform one edit. |
| Review the preview tests for brittle assertions. | [useful-tests](../../plugins/layers/skills/useful-tests/SKILL.md) | Always read pstack’s `principle-test-behavior-not-implementation`. After edits, apply `principle-prove-it-works`. Explicit TDD also uses Matt Pocock’s `tdd`. |
| Clean up the README and preview tests. | [ai-cleanup](ai-cleanup.md) | Apply both groups within the requested scope. The cleanup skill also coordinates broader repository work on request. |
| Run the same cases against two implementations. | `shaked-stack:side-by-side` | Use `useful-tests` to choose observations. Keep promised outcomes in `.out`. |
| Check what happens when the client saves a draft. | `contract-tests` or `closed-loop` | Both use the same assertion guidance for their client or user paths. |

For example, a version bump can leave the preview working. A browser check should catch a broken link.
If the About page promises the installed version, verify its label against the release manifest.
A review reports findings. A request to change tests includes verification.

### Check discovery

1. Refresh the installed plugins. Claude Code installs the stack dependencies together. On Codex use the installer or ai-deps for member plugins and external skills.
2. For an existing host, `setup update` previews changes. It moves `layers` from optional to required.
   Codex leaves Claude settings alone. A shared host may need a separate Claude update.
3. Run `setup check` in a fresh session. Confirm `shaked-stack:clean-docs`, `shaked-stack:useful-tests` and `shaked-stack:ai-cleanup` appear.
   Individual installs expose `layers:useful-tests` and `ai-cleanup:ai-cleanup` instead. Keep local cleanup workflows and schedules.
4. Check external dependencies with `requires`. Some pstack skills disable automatic selection.
   The entry points instruct the agent to read those installed skills directly.

## GitHub notifications

What the stack causes, and what setup avoids:

- **Pull requests under the owner's account.** Child sessions open PRs with `gh api -X POST repos/<repo>/pulls`, and the owner is the author. GitHub notifies an author of each review and comment on their own PR.
- **Codex review bot.** When automatic Codex review is on, the bot posts a review summary on every pull request, so each one notifies the owner. This is the likely cause of the unexpected updates (not confirmed; the owner can check the footer of one notification email). Open for the owner: turn off automatic Codex review for these repositories, or keep it and mute.
- **Example workflows.** `notify-labels.yml` and `notify-dispatch.yml` call the reusable `owner-updates-needs-you.yml` and `owner-updates-send.yml` in Shaked/ai, pinned by tag. `notify-labels.yml` runs when the owner adds the needs-you label, holds no secret, and starts `notify-dispatch.yml` on the default branch. `notify-dispatch.yml` sends, and can read the two Telegram values from a 1Password vault. Whether GitHub notifies the account that started a failed run is not checked here.
- **Setup** writes no assignee, review request or @mention for the owner. It does not subscribe anyone; GitHub's author rule above still applies.
- Task issues that sessions open under the owner's account also subscribe the owner as author. Setup cannot change that.

## Installed versions and host updates

The installer adds a build identifier to distinguish packages from different source revisions.
Setup strips the generated `+stack.<16 hex digits>` or `+ai-deps.<16 hex digits>` suffix
when reading a plugin manifest. Configs and changelogs still use three numeric components.
Setup compares them numerically, so 1.10.0 follows 1.9.0. A host without a recorded release
starts at the first changelog entry. Subsequent entries count toward the versions behind,
and only entries with host actions count as waiting steps.

Setup looks for members beside the stack in a checkout or under the newest version of
each plugin in a cache. It reads commands from the step files linked in the skill.
A supplied plugin inventory replaces local Claude discovery for that check.

Updates write the version record last so that a failed write can be retried. A repository
rename updates just the repository value in the board configuration and restores the old
configuration if the other write fails. The tests cover partial writes, failed restores,
and a missing model rule.

Setup accepts regular text files. The file checks cover named pipes, devices and virtual
files under `/proc` and `/sys`, including paths swapped during an open. Invalid encodings
and deeply nested data count as unreadable. Usage errors suppress the supplied values.
Assistant exports use fixed archive timestamps and validate repository names before
using them in shell commands. Only poll, status, notify and audit are assistant roles.
Notify and audit can run without a board.
