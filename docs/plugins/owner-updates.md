# Owner Updates

[Owner updates](../../plugins/owner-updates/skills/owner-updates/SKILL.md) sends the owner one short Telegram message of seven kinds: deploy, preview, needs-you, handoff, incident, alert and status. `message.py` builds it once and `channels/telegram.py` sends it; `notify.py` checks quiet hours, rate and dedupe, and reads the token only from the variable named in `.claude/stack.json`. Set `NOTIFY_DRY_RUN=1` to see the text without sending. `needs_you.py` decides when an issue or PR needs the owner, and two example GitHub workflows (label and dispatch) send from Actions with read-only permissions.

**Claude Code**

```sh
claude plugin marketplace add Shaked/ai
claude plugin install owner-updates@shaked-plugins
```

**Codex**

```sh
codex plugin marketplace add Shaked/ai
codex plugin add owner-updates@shaked-plugins
```
