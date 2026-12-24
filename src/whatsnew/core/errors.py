class WhatsnewError(Exception):
    """An error whose message can be shown to the user as it is."""


class KeyRefusedError(WhatsnewError):
    """The service wants another key."""
