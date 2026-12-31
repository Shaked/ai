# Metrics

[Metrics emit](../../plugins/metrics/skills/metrics-emit/SKILL.md) joins a repository with a central metrics service (one line on its source list) and holds the event shape, its caps and the dry run. [Metrics read and act](../../plugins/metrics/skills/metrics-read-act/SKILL.md) reads the service's summary, decides what is a problem, names one cause, opens an issue from a template with the numbers and never changes a limit. The app name, repository and service addresses come from `.claude/metrics.json` (they were the `metrics` section of `.claude/agent-kit.json` before the plugin moved into this repository; move them), read by `scripts/metrics-config.py`; `scripts/finding-check.py` checks the issue body.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install metrics@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add metrics@shaked-plugins
```
