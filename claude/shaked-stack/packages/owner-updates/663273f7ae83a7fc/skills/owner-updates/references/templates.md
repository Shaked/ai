# Templates

Text is HTML-escaped and control characters are removed. A link is plain text unless it is plain `https://` (no user, port, space or backslash) on an allowed host ([config.md](config.md)). E-mail addresses, `@logins`, the owner's login, local paths, long numbers and token-shaped strings become `[email]`, `[user]`, `[path]`, `[number]` or `[hidden]`.

`--headline-key`: `deploy-live`, `preview-ready`, `review-started`, `pr-merged`, `release-published`, `issue-closed`, `issue`, `pr`, or a key from `telegram.headlines`.

When Telegram rejects the HTML, the same lines go as plain text; a link shows as `<label> <url>`.
