# Artifact Style

[Artifact Style](../../plugins/artifact-style/skills/artifact-style/SKILL.md) gives every artifact and standalone HTML page one look: white paper, violet actions, system type and a dark theme. The skill has a [tokens file](../../plugins/artifact-style/skills/artifact-style/references/tokens.css) to copy into the page, and the widths and themes to check before a page is published. A host repository with its own `DESIGN.md` keeps that file for pages that show its product.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install artifact-style@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add artifact-style@shaked-plugins
```
