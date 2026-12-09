"""Base of the coded errors: the message carries a text KEY and parameters instead of a sentence (texts: common/constants/),
so the API answer is {"detail": <filled text>, "error": {"key": ..., "params": {...}}} and the frontend prints its own text.
The subclasses also inherit the built-in type the app maps to an HTTP status (ValueError 400, LookupError 404, RuntimeError 502,
PermissionError 403), so every `except ValueError` written before the coded errors existed keeps working."""
from ...constants.BAFieldConstants import BAFieldConstants
from ...literals.BAHttpLiterals import BAHttpLiterals


class BACodedError:
    status = BAHttpLiterals.STATUS_BAD_REQUEST

    def __init__(self, msg, **params):
        self.msg, self.key, self.params = msg, msg.key, params
        super().__init__(msg.fill(**params))

    def body(self):
        return {BAFieldConstants.DETAIL: str(self), BAFieldConstants.ERROR: {BAFieldConstants.KEY: self.key, BAFieldConstants.PARAMS: {k: v if isinstance(v, (int, float, str, bool)) or v is None else str(v) for k, v in self.params.items()}}}
