"""404 — the row or resource named in the request does not exist (a LookupError)."""
from .BACodedError import BACodedError
from ...literals.BAHttpLiterals import BAHttpLiterals


class BANotFoundError(BACodedError, LookupError): status = BAHttpLiterals.STATUS_NOT_FOUND
