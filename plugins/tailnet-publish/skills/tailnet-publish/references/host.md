# Host settings

| Option | Default |
|---|---|
| `--state-dir` | `~/.local/share/yanki-tailnet-pages`, with a manifest and versioned snapshots per slug |
| `--server-port` | 8082, on loopback |
| `--tailscale`, `--caddy`, `--curl`, `--node` | The tool found on `PATH` |

- Only the `public` folder under the state folder is served.
- The host name comes from `tailscale status --json`. It is not stored in the skill.
- On macOS a user launch agent keeps Caddy running after login. The script refuses a port that another service uses.
- Keep the default state folder. Pages that are already published depend on it.

`assets/markdown-it.cjs` is a pinned copy of markdown-it. Its license is beside it.
