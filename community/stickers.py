"""Compatibility with the old Reply.sticker_label property, without a sticker set."""


def label(key):
    """Return an empty label for every saved key."""
    return ""
