# Shaked/ai

Plugins for Claude Code and Codex. Each plugin holds skills, and some add hooks or scripts. Shaked's repositories share them through the `shaked-stack` plugin.

## Install

Run the same command again to update. The public installer needs Git and Python 3.9 or newer.
It builds a local `shaked-plugins` marketplace for Claude Code and Codex and a Grok Build plugin.
The checkout branch uses the dependency manager when it is present.

```bash
if [ -d ai-deps ]; then
  (cd ai-deps && python3 ./ai-deps sync)
else
  curl -fsSL https://raw.githubusercontent.com/Shaked/ai/main/install.sh | sh
fi
```

In a new session, start a skill directly. Setup is only for configuring a repository.

| Client | Example |
| --- | --- |
| Claude Code | `/shaked-stack:review-capabilities` |
| Codex | Type `$shaked-stack:` and choose `review-capabilities` |
| Grok Build | `/shaked-stack-review-capabilities` |
| Grok Bot | Ask for `shaked-stack:review-capabilities` using the guide below |

The installer prints a stable `SKILLS.md` path. In [Grok Bot](https://docs.grok.com/grok-bot/skills-routines-and-automations),
give a Bot with access to that folder the path and ask it to save the guide as a skill named
Shaked Stack. Enable it under **Connect apps → Private skills**. Installing Grok Build does not
register skills with a Bot. Scripts, credentials and session tools still depend on the client.

The public installer builds from the marketplace list each time, skipping `dispatcher-board`.
It keeps individual Claude Code and Codex plugins available under their original names and leaves
hooks in those plugins. It keeps the marketplace pins for pstack, mattpocock-skills and humanizer
and never folds them into Shaked Stack. Grok Build receives the Shaked skills and commands.
The local marketplace lives under `${XDG_DATA_HOME:-$HOME/.local/share}/shaked-plugins`.
It replaces the original Shaked/ai registration on first use. If another marketplace already
provides the stack, Claude Code and Codex keep that installation. Rerun the snippet to refresh
the generated bundle. A direct install from the source marketplace still provides the individual
plugins and the original setup skill.

Or add the marketplace once and install one plugin by the name in the table.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install <name>@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add <name>@shaked-plugins
```

To set up a repository, install `shaked-stack` and ask for `setup`. The setup turns on the required plugins and the optional ones you choose.

## Plugins

Each plugin's page has its settings and how to call it.

| Plugin | Name | What it does |
| --- | --- | --- |
| [Shaked Stack](docs/plugins/shaked-stack.md) | `shaked-stack` | Sets up the stack. [clean-docs](plugins/shaked-stack/skills/clean-docs/SKILL.md) combines technical-writing, unslop and Humanizer for technical docs. |
| [Templated Responses](docs/plugins/templated-responses.md) | `templated-responses` | Keeps replies to the owner plain: the answer first, steps only when the owner has one. Required. |
| [Observability](docs/plugins/observability.md) | `observability` | Makes an agent read the live app's errors, logs and usage before it explains a problem. Required. |
| [Artifact Style](docs/plugins/artifact-style.md) | `artifact-style` | Gives every artifact page the same colors, type and dark theme. Required. |
| [Layers](plugins/layers/README.md) | `layers` | Required by the stack. Runs the same cases with fakes and real parts. Use [useful-tests](plugins/layers/skills/useful-tests/SKILL.md) to decide what deserves coverage and find checks that miss real bugs. |
| [Contract Tests](docs/plugins/contract-tests.md) | `contract-tests` | End-to-end tests with no person, client binary or model call, and the rule for when a feature is done. |
| [Feature Flags](docs/plugins/feature-flags.md) | `feature-flags` | Puts new behaviour behind a named flag that changes without a deploy. |
| [Code for Capabilities](docs/plugins/code-for-capabilities.md) | `code-for-capabilities` | Reviews shared code whose behaviour varies by product, environment or provider. |
| [PR Workflow](docs/plugins/pr-workflow.md) | `pr-workflow` | The order of work for an agent that changes a GitHub repository. |
| [AI Cleanup](docs/plugins/ai-cleanup.md) | `ai-cleanup` | Coordinates useful-tests and clean-docs for mixed requests. Preserves local cleanup rules. |
| [Dispatcher Board](docs/plugins/dispatcher-board.md) | `dispatcher-board` | Runs child sessions from one GitHub board issue, reviews and merges their pull requests. |
| [Task Janitor](docs/plugins/task-janitor.md) | `task-janitor` | Finds finished, duplicate, stale and stuck work with read-only scripts. |
| [Owner Updates](docs/plugins/owner-updates.md) | `owner-updates` | Sends the owner one short Telegram message per event. |
| [Metrics](docs/plugins/metrics.md) | `metrics` | Sends usage events to a central service, and reads its summary to open an issue. |
| [Permissions](docs/plugins/permissions.md) | `permissions` | Lets read-only shell commands run without a prompt. |
| [Tailnet Publish](docs/plugins/tailnet-publish.md) | `tailnet-publish` | Puts an HTML or Markdown document on the private tailnet. |
| [Phone sign-in over Tailscale](docs/plugins/tailnet-callback.md) | `tailnet-callback` | Finishes a sign-in meant for a computer from a phone. |

## Local evals

Sign in to Codex and Claude Code, then run `pre-commit install` with [pre-commit](https://pre-commit.com/#installation) installed. The hook runs for staged plugin, marketplace, or eval changes. Run `python3 evals/run.py` anytime and see `results.json` for the results.

If you installed the original Git hook, run `git config --local --unset core.hooksPath` before installing pre-commit.
