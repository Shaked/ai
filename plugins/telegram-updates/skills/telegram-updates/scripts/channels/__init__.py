"""Channels: one module per place a message can go.

A channel module has two functions:

    render(message, cfg) -> dict
        Build what the channel will send from a message (see message.py). No network, no environment.

    send(rendered, post, secrets, silent) -> HTTP status
        Send what render returned. `post` is the function notify.py passes in and the only way out;
        a channel never opens a connection itself. `secrets` are the values notify.py read from the
        variables the config names; `silent` asks for no sound.
"""
