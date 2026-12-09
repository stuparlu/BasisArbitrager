"""An error with an explicit status (401, 403, 429) and optional headers (Retry-After), raised where the built-in types
(ValueError/LookupError/...) would lie about the status."""
from .BACodedError import BACodedError


class BAHttpError(BACodedError, Exception):
    def __init__(self, status, msg, headers=None, **params):
        self.status, self.headers = status, headers or {}
        super().__init__(msg, **params)
