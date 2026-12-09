"""400 — a value the caller sent is not acceptable (a ValueError, so existing `except ValueError` handlers keep catching it)."""
from .BACodedError import BACodedError
from ...literals.BAHttpLiterals import BAHttpLiterals


class BABadRequestError(BACodedError, ValueError): status = BAHttpLiterals.STATUS_BAD_REQUEST
