"""Fixed numbers of the HTTP layer: the status codes the backend raises. Read as `BAHttpLiterals.STATUS_NOT_FOUND`
(BAHttpConstants holds the strings: headers, methods, media types)."""


class BAHttpLiterals:
    """One class per literals type, the class named after the file."""

    STATUS_BAD_REQUEST = 400
    STATUS_UNAUTHORIZED = 401
    STATUS_FORBIDDEN = 403
    STATUS_NOT_FOUND = 404
    STATUS_TOO_MANY_REQUESTS = 429
    STATUS_BAD_GATEWAY = 502
