# Shaked/ai

Plugins for Claude Code and Codex. Each plugin holds skills, and some add hooks or scripts. Shaked's repositories share them through the `shaked-stack` plugin.

## Install

Everything at once, for each of Claude Code, Codex and Grok Build on the machine. Run it again to update:

```sh
curl -fsSL https://raw.githubusercontent.com/Shaked/ai/main/install.sh | sh
```

In Claude Code, `shaked-stack` alone brings every other plugin here but `dispatcher-board`, and `pstack`, `mattpocock-skills` and `humanizer`. The marketplace takes those three from their own repositories at a pinned commit, and copies nothing. To follow new versions, turn on auto-update for `shaked-plugins` in `/plugin`. The installer reads its list from the marketplace, so a plugin that reaches `main` here is installed by its next run. It leaves a tool alone when it already has `shaked-stack` from another marketplace, so nothing installs twice. The Grok Build step is untested.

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
| [Shaked Stack](docs/plugins/shaked-stack.md) | `shaked-stack` | Sets a repository up with the stack: configs, labels, the model rule and the required plugins. |
| [Templated Responses](docs/plugins/templated-responses.md) | `templated-responses` | Keeps replies to the owner plain: the answer first, steps only when the owner has one. Required. |
| [Observability](docs/plugins/observability.md) | `observability` | Makes an agent read the live app's errors, logs and usage before it explains a problem. Required. |
| [Artifact Style](docs/plugins/artifact-style.md) | `artifact-style` | Gives every artifact page the same colors, type and dark theme. Required. |
| [Layers](plugins/layers/README.md) | `layers` | Builds a feature with fakes first, then one real part per layer, against the same case files. |
| [Contract Tests](docs/plugins/contract-tests.md) | `contract-tests` | End-to-end tests with no person, client binary or model call, and the rule for when a feature is done. |
| [Feature Flags](docs/plugins/feature-flags.md) | `feature-flags` | Puts new behaviour behind a named flag that changes without a deploy. |
| [Code for Capabilities](docs/plugins/code-for-capabilities.md) | `code-for-capabilities` | Reviews shared code whose behaviour varies by product, environment or provider. |
| [PR Workflow](docs/plugins/pr-workflow.md) | `pr-workflow` | The order of work for an agent that changes a GitHub repository. |
| [AI Cleanup](docs/plugins/ai-cleanup.md) | `ai-cleanup` | Removes the clutter that coding agents leave, in one small pull request. |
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
