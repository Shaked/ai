"""WhatsApp channel: not built. render and send raise until it is; no setting turns it on."""

# TODO: needs its secret variable NAMES in the updates config (an access token and a phone number id; never values) and a send primitive in notify.py, like telegram's post.


def render(message, cfg):
    raise NotImplementedError("whatsapp channel: not implemented")


def send(rendered, post, secrets, silent):
    raise NotImplementedError("whatsapp channel: not implemented")
