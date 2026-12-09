"""Shared by the feed modules."""


class BARecycle(Exception):
    """Planned reconnect: a fresh connection before the venue's maximum connection age."""
