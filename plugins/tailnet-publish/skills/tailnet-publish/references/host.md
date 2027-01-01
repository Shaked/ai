# Host settings

| Option | Default |
|---|---|
| `--state-dir` | `~/.local/share/tailnet-pages`, with a manifest and versioned snapshots per slug |
| `--server-port` | 8082, on loopback |
| `--tailscale`, `--caddy`, `--curl`, `--node` | The tool found on `PATH` |

- Only the `public` folder under the state folder is served.
- The host name comes from `tailscale status --json`. It is not stored in the skill.
- On macOS a user launch agent keeps Caddy running after login. The script refuses a port that another service uses.
- Tailscale treats `/docs/<slug>` and `/docs/<slug>/` as one route, so either spelling counts as a collision.
- The first HTTPS route creates the port 443 listener, and removing the last one removes it.
- If the host serves a navigation script at `/nav.js`, each published page loads it. The source file is not changed.
- That script sets `data-theme` on `<html>` to `light` or `dark`. A Markdown page has colors for both. Give an HTML document dark colors in `:root[data-theme="dark"]`.
- Keep the default state folder. Pages that are already published depend on it.

`assets/markdown-it.cjs` is a pinned copy of markdown-it. Its license is beside it.
