# Templates

Messages are at most five lines. A line with nothing to say is left out. Text is HTML-escaped and control characters are removed. A link is plain text unless it is plain `https://` (no user, port, space or backslash) on an allowed host ([config.md](config.md)). E-mail addresses, `@logins`, the owner's login, local paths, long numbers and token-shaped strings become `[email]`, `[user]`, `[path]`, `[number]` or `[hidden]`.

## status ✅

```
✅ <b><app></b> · <a href="<run or site>"><fixed headline></a>
<short commit> <title>
```

`--headline-key`: `deploy-live` (Production is live; the `deploy` kind), `preview-ready`, `review-started`, `pr-merged`, `release-published`, `issue-closed`, or a key from `telegram.headlines`. Never a needs-you line.

## needs-you 🙋

```
🙋 <b><app></b> · <a href="<ask comment>">An issue needs you | A PR needs you</a>
Needs you: <the ask, one line cut to 120, else "open it and answer">
```

`--headline-key issue` (default) or `pr`. What to do in plain words and one link, nothing else: the reply skill's shape.

## handoff 📦

```
📦 <b><app></b> · <a href="<handoff comment>">Handoff: <issue title></a>
<TL;DR line, cut to 200>
Needs you: <action>              (only with --needs)
```

## incident 🚨

```
🚨 <b><app></b> · <a href="<run or issue>"><what failed></a>
<what, how much over, since when>
Needs you: <first step>          (left out when agents handle it)
```

## Plain text

The same lines without HTML; a link shows as `<label> <url>`. Used only when Telegram rejects the HTML (HTTP 400 parse error).
