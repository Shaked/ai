---
name: tailnet-callback
description: Finish a Codex MCP sign-in from a phone over Tailscale when localhost points to the phone.
---

Prefer desktop sign-in with phone approval. If the user cannot edit addresses, keep the callback on the desktop.

For one authorized phone on the same account, keep `codex mcp login SERVER --no-browser` running.
Run `python3 -I <skill dir>/scripts PORT` for its loopback port.
Only on the phone, replace the final redirect’s loopback host with the printed address.
Never share callback URLs, log codes, expose services publicly or change policies.

Stop on ambiguity. Confirm shutdown within ten minutes. Verify tool visibility and a safe read separately. Report permission errors.
