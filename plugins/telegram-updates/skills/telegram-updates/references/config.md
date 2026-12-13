# Config

Section `telegram` of the host's `.claude/stack.json` (or `--config <path>`). Other sections are ignored. It holds names only, never the value of a secret.

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `false` | Off until the owner turns it on. |
| `tokenEnv` | `TELEGRAM_BOT_TOKEN` | NAME of the variable holding the bot token; must start with `TELEGRAM_`. |
| `chatEnv` | `TELEGRAM_CHAT_ID` | NAME of the variable holding the chat id; must start with `TELEGRAM_`. |
| `appName` | repository name | Shown in bold, cut to 40. |
| `siteUrl`, `previewUrl` | none | https only; their hosts join the link allowlist. |
| `transport` | `actions` | `direct` sends and keeps local state for rate and dedupe. `actions` runs in a workflow and reads the workflow's own runs instead ([rules.md](rules.md)). |
| `kinds` | needs-you, incident on; handoff, status off | Which kinds send. |
| `labels` | `{}` | `needsYou` (default `owner`) and `parked` (default `parked`) label names for `needs_you.py`. |
| `settleSeconds` | `300` | Wait before the needs-you decision, 0 to 3600. |
| `quietHours` | none | `{"start": "22:00", "end": "07:00", "tz": "<IANA zone>"}`, times as `HH:MM`. |
| `quietMode` | incident loud, needs-you and handoff silent, status skip | What happens in quiet hours. |
| `rate` | `{"perHour": 6, "perItemPerDay": 1}` | See [rules.md](rules.md). |
| `headlines` | `{}` | Extra status headlines: `{"<key>": "<words>"}`. |

Shared top-level keys read here: `repo` (`owner/name`), `ownerLogin` and `ownerName` (both never sent).

An unknown key in `telegram`, or any key starting with `allow` (in `telegram` at any depth, or at the top level), stops the script with `ERR:config <key>`, as does a value of the wrong type. The API host is fixed in the script; no key or variable changes it.

## Example

```json
{
  "repo": "<owner>/<repo>",
  "ownerLogin": "<login>",
  "telegram": {
    "enabled": true,
    "appName": "<App>",
    "siteUrl": "https://<site host>",
    "transport": "direct",
    "kinds": {"needs-you": true, "incident": true, "handoff": true, "status": false},
    "quietHours": {"start": "22:00", "end": "07:00", "tz": "<Area/City>"},
    "headlines": {"cart-live": "Cart is live"}
  }
}
```
