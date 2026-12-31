# Tailnet Publish

[Tailnet Publish](../../plugins/tailnet-publish/skills/tailnet-publish/SKILL.md) puts an HTML or Markdown document on your private tailnet at `/docs/<slug>`. It adds one Tailscale Serve route per document, checks the content over HTTPS and keeps every other route. It never turns on Funnel. It needs Python 3, curl, Caddy and Tailscale, and Node.js for Markdown.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install tailnet-publish@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add tailnet-publish@shaked-plugins
```
