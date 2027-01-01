"""Telegram channel: render a message as Bot API text or a picture with a caption, and send it through `post`.

`post(token, method, fields)` is notify.py's one network call; a picture adds the PNG bytes as a 4th argument.
"""

import html
from pathlib import Path
import re

from message import LIMITS, clean, https_host, layout, prepare, template

PNG = b"\x89PNG\r\n\x1a\n"


class Html:
    esc = staticmethod(html.escape)

    def __init__(self, cfg):
        self.cfg = cfg

    def bold(self, text):
        return f"<b>{html.escape(text)}</b>"

    def link(self, label, url):
        label = clean(label, 200)
        if https_host(url, self.cfg["secrets"]) not in self.cfg["hosts"]:
            return html.escape(label)
        return f'<a href="{html.escape(url)}">{html.escape(label)}</a>'


class Plain(Html):
    esc = staticmethod(lambda text: text)

    def bold(self, text):
        return text

    def link(self, label, url):
        label = clean(label, 200)
        return f"{label} {url}" if https_host(url, self.cfg["secrets"]) in self.cfg["hosts"] else label


def picture(found, root):
    """(PNG bytes, relative path) of a picture inside the checkout; (None, None) on any problem."""
    path = (found or {}).get("path", "")
    if not path or path.startswith("/") or ".." in path or not path.endswith(".png"):
        return None, None
    try:
        base = Path(root).resolve()
        target = (base / path).resolve()  # follows symlinks: the real file must still be inside
        if base not in target.parents or not target.is_file():
            return None, None
        with open(target, "rb") as handle:
            data = handle.read(LIMITS["pictureBytes"] + 1)
    except (OSError, ValueError, RuntimeError):  # RuntimeError: a symlink loop, before Python 3.13
        return None, None
    if len(data) > LIMITS["pictureBytes"] or not data.startswith(PNG):
        return None, None
    return data, path


def render(message, cfg):
    """{"method", "html", "plain", "photo", "picture"}: the same text twice (HTML, plain) and the picture, if any."""
    ready = prepare(message, cfg)
    text, size = template(ready["kind"]), LIMITS["text"]
    photo, path = picture(ready.get("picture"), cfg["root"])
    return {"method": "sendPhoto" if photo else "sendMessage", "photo": photo, "picture": path,
            "html": layout(ready, text, Html(cfg))[:size], "plain": layout(ready, text, Plain(cfg))[:size]}


def visible(text):
    return html.unescape(re.sub(r"<[^>]+>", "", text))


def cut_caption(text, plain=False):
    """A caption within the limit: whole lines dropped from the end, then a last line `…`. Plain text is measured as it is."""
    limit, size = LIMITS["caption"], (len if plain else lambda t: len(visible(t)))
    if size(text) <= limit:
        return text
    lines = text.split("\n")
    while lines and size("\n".join([*lines, "…"])) > limit:
        lines.pop()
        while lines and not lines[-1]:
            lines.pop()
    return "\n".join([*lines, "…"])


def send(rendered, post, secrets, silent):
    """Send rendered; returns the HTTP status. secrets is (bot token, chat id)."""
    token, chat = secrets
    quiet = "true" if silent else "false"

    def attempt(method, body, plain, *photo):
        if method == "sendPhoto":
            fields = {"chat_id": chat, "caption": cut_caption(body), "parse_mode": "HTML", "disable_notification": quiet}
        else:
            fields = {"chat_id": chat, "text": body, "parse_mode": "HTML", "disable_notification": quiet,
                      "link_preview_options": '{"is_disabled": true}'}
        status, answer = post(token, method, fields, *photo)
        if status == 400 and "parse" in str((answer or {}).get("description", "")).lower():
            fields["caption" if method == "sendPhoto" else "text"] = cut_caption(plain, True) if photo else plain
            del fields["parse_mode"]
            status, answer = post(token, method, fields, *photo)
        return status

    if rendered["method"] == "sendPhoto":
        try:
            status = attempt("sendPhoto", rendered["html"], rendered["plain"], rendered["photo"])
        except OSError:  # a timeout or network error (URLError, TimeoutError): the text is sent once, as below
            status = None
        if status in (200, 401, 403):
            return status
    return attempt("sendMessage", rendered["html"], rendered["plain"])
