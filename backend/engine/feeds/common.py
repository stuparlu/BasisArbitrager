"""Shared by the feed modules."""
import time


def now_ms(): return int(time.time() * 1000)


class Recycle(Exception):
    """Planned reconnect: a fresh connection before the venue's maximum connection age."""
