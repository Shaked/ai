# Telegram notices

Shaked gets short Telegram messages about this repository from the owner-updates plugin of the shared stack
(`Shaked/ai`, tag `owner-updates-v0.3.2`). Its `notify.py` builds and sends each message. This repository has no sender and no
template of its own. Every message starts with `Shaked AI stack`, because the chat is shared by all projects.

| Workflow | Kinds sent |
|---|---|
| `notify-labels.yml` | `needs-you`: Shaked adds the label `owner`, and the newest agent comment asks him something |
| `notify-dispatch.yml` | `incident`, started by hand. `handoff` and `status` print `notify skipped: disabled` until `telegram.kinds` turns them on |

This repository deploys nothing, so it sends no `deploy` notice.

Settings: the `telegram` section of [`.claude/stack.json`](../../.claude/stack.json). Plugin docs at the tag:
[SKILL.md](https://github.com/Shaked/ai/blob/owner-updates-v0.3.2/plugins/owner-updates/skills/owner-updates/SKILL.md) and
[rules.md](https://github.com/Shaked/ai/blob/owner-updates-v0.3.2/plugins/owner-updates/skills/owner-updates/references/rules.md).

## Secrets

No Telegram value is stored here. `notify-dispatch.yml` reads the items `TELEGRAM_NOTIFY_BOT_TOKEN` and
`TELEGRAM_NOTIFY_CHAT_ID` from the 1Password vault when it runs, with the secret `OP_SERVICE_ACCOUNT_TOKEN` of the
environment `vault-public`, which only `main` may use. `notify-labels.yml` holds no secret: it starts `notify-dispatch.yml` on
`main` with the kind `needs-you` and the number of the item, and that run sends.

## Test without sending

Run `notify-dispatch.yml` on `main` with kind `status` and any open issue number. It ends green and prints
`notify skipped: disabled`.

## Turn it off

Set `telegram.enabled` to `false` in `.claude/stack.json`, or one kind to `false` in `telegram.kinds`.

## Never in a message

A token, a chat id, a login name, a diff, a log or a file path.

## Checking the example callers

Run `python3 -m unittest discover -s evals -p test_update_workflows.py`. The offline checks exercise the example callers and the shared workflows. They check real inputs, permissions, secret names, runner selection, checkout sources, release tags, cancellation and deduplication. The shell checks use fake values and require malformed inputs to fail without printing them. PyYAML adds a syntax check when installed. No bot credentials are needed.

The examples default to the repository owner and the `owner` label. Set an explicit login for an organization. Keep the label consistent with `telegram.labels.needsYou`. Test both examples before updating a host’s release pin.
