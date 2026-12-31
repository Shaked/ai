# Phone sign-in over Tailscale

[Phone sign-in](../../plugins/tailnet-callback/skills/tailnet-callback/SKILL.md) helps when a phone opens a sign-in meant for a computer.
Start in the desktop browser when the provider supports phone approval. Approve on the phone and leave the browser open on the computer.
The return goes straight to the waiting app. There is no address to edit.

For a loopback redirect, the optional helper accepts one connection from a single online phone on the same Tailscale account.
It requires Python 3.10+, `tailscale`, `lsof`, `ps` and a waiting Codex CLI on macOS or Linux.
It stops after one connection, a listener or device change, cancellation, or ten minutes.
This fallback requires editing the final host on the phone. Keep the full return URL private.

| Client | Install from the configured marketplace | Invoke |
| --- | --- | --- |
| Claude Code | `claude plugin install tailnet-callback@shaked-plugins` | `/tailnet-callback:tailnet-callback` |
| Codex | `codex plugin add tailnet-callback@shaked-plugins` | `$tailnet-callback` |
