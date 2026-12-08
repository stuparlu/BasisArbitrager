"""Errors that carry a text KEY and parameters instead of a sentence (texts: backend/strings.py). They subclass the built-in types the app already
maps to HTTP statuses (ValueError 400, LookupError 404, RuntimeError 502, PermissionError 403), so every `except ValueError` keeps working.
The HTTP answer is {"detail": <text>, "error": {"key": ..., "params": {...}}}: the frontend prints its own text for the key."""


class Coded:
    status = 400

    def __init__(self, msg, **params):
        self.msg, self.key, self.params = msg, msg.key, params
        super().__init__(msg.fill(**params))

    def body(self):
        return {"detail": str(self), "error": {"key": self.key, "params": {k: v if isinstance(v, (int, float, str, bool)) or v is None else str(v) for k, v in self.params.items()}}}


class BadRequest(Coded, ValueError): status = 400
class NotFound(Coded, LookupError): status = 404
class Forbidden(Coded, PermissionError): status = 403
class Upstream(Coded, RuntimeError): status = 502


class HttpError(Coded, Exception):
    """An error with an explicit status (401, 403, 429) and optional headers (Retry-After)."""
    def __init__(self, status, msg, headers=None, **params):
        self.status, self.headers = status, headers or {}
        super().__init__(msg, **params)
