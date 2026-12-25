# Telegram notices

Shaked gets short Telegram messages about this repository from the owner-updates plugin of the shared stack
(`Shaked/ai`, tag `owner-updates-v0.2.2`). Its `notify.py` builds and sends each message. This repository has no sender and no
template of its own. Every message starts with `Shaked AI stack`, because the chat is shared by all projects.

| Workflow | Kinds sent |
|---|---|
| `notify-labels.yml` | `needs-you`: Shaked adds the label `owner`, and the newest agent comment asks him something |
| `notify-dispatch.yml` | `incident`, started by hand. `handoff` and `status` print `notify skipped: disabled` until `telegram.kinds` turns them on |

This repository deploys nothing, so it sends no `deploy` notice.

Settings: the `telegram` section of [`.claude/stack.json`](../../.claude/stack.json). Plugin docs at the tag:
[SKILL.md](https://github.com/Shaked/ai/blob/owner-updates-v0.2.2/plugins/owner-updates/skills/owner-updates/SKILL.md) and
[rules.md](https://github.com/Shaked/ai/blob/owner-updates-v0.2.2/plugins/owner-updates/skills/owner-updates/references/rules.md).

## Secrets

Two repository secrets, the same bot and chat as every other project: `TELEGRAM_NOTIFY_BOT_TOKEN` and
`TELEGRAM_NOTIFY_CHAT_ID`. The 1Password vault holds the originals under the same names. Both workflows start on label
events or call the stack's workflow, where the vault is not read, so the repository stores a copy. Without the two
secrets a run prints `notify skipped: no Telegram secrets` and stays green.

## Test without sending

Run `notify-dispatch.yml` on `main` with kind `status` and any open issue number. It ends green and prints
`notify skipped: disabled`.

## Turn it off

Set `telegram.enabled` to `false` in `.claude/stack.json`, or one kind to `false` in `telegram.kinds`.

## Never in a message

A token, a chat id, a login name, a diff, a log or a file path.
