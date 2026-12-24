---
name: tailnet-publish
description: >
  Publish HTML or Markdown documents and selected assets through this machine's private Tailscale web service.
  Markdown gets a readable web page and a raw .md URL. Use to share, update, inspect, or remove a document
  from any project. Does not enable public hosting.
---

# Publish a document through Tailscale

`<skill dir>` is this file's folder. `scripts/publish.py` copies the selected files into durable storage,
adds one Tailscale Serve route at `/docs/<slug>`, checks the content over HTTPS and keeps every other route.

It needs Python 3, curl, Caddy, and the host's Tailscale CLI and daemon. Markdown also needs Node.js.
Its renderer is bundled, so publishing downloads nothing.

## Publish

1. Read the document first. Publishing shows it to every device and user the tailnet policy allows.
   It does not make it public on the internet. Never publish credentials or private project files.
2. Choose a slug from the project and the document name. Use the same slug to update that document later.
3. Run:

   ```bash
   python3 <skill dir>/scripts/publish.py publish /absolute/path/to/document.html --slug project-document
   ```

4. Pass each local file the document needs with `--asset`, relative to the document's folder. Folders are not copied.
   Change root-relative URLs to `/docs/<slug>/` first.

For `.md` files and for HTML with a Markdown source, read [Markdown](references/markdown.md).

## Inspect or remove

```bash
python3 <skill dir>/scripts/publish.py status --slug project-document
python3 <skill dir>/scripts/publish.py remove --slug project-document
```

`remove` turns off that one route and keeps the snapshots for recovery.

## Rules

- Never run `tailscale serve reset`, turn on Funnel, or change access policies or the root route.
- If the route belongs to another publisher, choose another slug.
- The script refuses path traversal, symlink assets, route collisions and a port with Funnel on.
  A failed publication restores the earlier route. Report the refusal; do not work around it.
- Do not ask for a system password. Caddy serves the files on loopback, and Tailscale forwards one path to it.
- Run on the host that runs the Tailscale daemon. From a container, use a host-execution tool that is already set up.
  If there is none, say so. Do not install a second daemon or expose the host socket.

Read [Host settings](references/host.md) to change the storage folder, the port or a tool path.

## Report

- Give the HTTPS URL as a link. Say that it needs Tailscale and that the host must stay online.
- Give the checked content digest, and say whether the existing routes were kept.
- The check runs on the host. Do not say another device opened the page unless one did.
