# Feature Flags

[Feature Flags](../../plugins/feature-flags/skills/feature-flags/SKILL.md) puts new behaviour behind a named flag with two or more values, set by audience (`none`, `admin`, `all`) or chosen by each user. It holds the resolution order, when to add and remove a flag, a conformance fixture every project runs in its own tests, and a reference schema and resolver in SQL and pseudo-code.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install feature-flags@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add feature-flags@shaked-plugins
```
