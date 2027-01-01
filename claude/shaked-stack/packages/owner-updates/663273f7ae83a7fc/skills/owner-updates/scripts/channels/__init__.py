"""Channels: one module per place a message can go.

A channel module has two functions:

    render(message, cfg) -> dict
        Build what the channel will send from a message (see message.py). No network, no environment.

    send(rendered, post, secrets, silent) -> HTTP status
        Send what render returned. `post` is the function notify.py passes in and the only way out;
        a channel never opens a connection itself. `secrets` are the values notify.py read from the
        variables the config names; `silent` asks for no sound.

NAMES lists the channels. Only telegram is built; slack and whatsapp are stubs that raise until built.
"""

import importlib

NAMES = ("telegram", "slack", "whatsapp")


def get(name):
    """The channel module called name; KeyError for a name not in NAMES."""
    if name not in NAMES:
        raise KeyError(name)
    return importlib.import_module(f"channels.{name}")
