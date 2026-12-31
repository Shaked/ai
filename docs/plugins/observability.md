# Observability

[Observability](../../plugins/observability/skills/observability/SKILL.md) makes an agent look at what a live app recorded before it explains a problem and after each deploy: errors, logs and usage numbers. It also sets that up in a project and checks it. It needs no tool of its own and names no vendor.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install observability@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add observability@shaked-plugins
```
