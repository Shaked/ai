"""Slack channel: not built. render and send raise until it is; no setting turns it on."""

# TODO: needs its secret variable NAMES in the updates config (a bot token and a channel id; never values) and a send primitive in notify.py, like telegram's post.


def render(message, cfg):
    raise NotImplementedError("slack channel: not implemented")


def send(rendered, post, secrets, silent):
    raise NotImplementedError("slack channel: not implemented")
