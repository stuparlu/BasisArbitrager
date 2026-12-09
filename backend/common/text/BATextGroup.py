"""Read-only namespace built from a nested dict: a dict becomes a BATextGroup, a string becomes a BATextMessage that knows its
key path (`errors.auth.notLoggedIn`). A missing key fails at import time, never at request time."""
from typing import Any

from ..constants.BAPatternConstants import BAPatternConstants
from .BATextMessage import BATextMessage


class BATextGroup:
    def __init__(self, path, tree):
        for k, v in tree.items():
            p = f"{path}{BAPatternConstants.DOT}{k}" if path else k
            object.__setattr__(self, k, BATextGroup(p, v) if isinstance(v, dict) else BATextMessage(v, p))

    def __setattr__(self, k, v): raise AttributeError(BAPatternConstants.TEXTS_ARE_CONSTANTS)

    def __getattr__(self, k: str) -> Any:             # typing only: a missing key still fails at import
        raise AttributeError(f"{BAPatternConstants.NO_TEXT_MESSAGE}{k}")

    @staticmethod
    def leaves(tree, path=BAPatternConstants.EMPTY):
        """[(key, text)] of a nested dict, for tests and for the parity check with the frontend."""
        for k, v in tree.items():
            p = f"{path}{BAPatternConstants.DOT}{k}" if path else k
            if isinstance(v, dict): yield from BATextGroup.leaves(v, p)
            else: yield p, v
