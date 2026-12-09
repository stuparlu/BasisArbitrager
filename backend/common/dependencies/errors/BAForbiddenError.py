"""403 — the caller may not see or change that (a PermissionError)."""
from .BACodedError import BACodedError
from ...literals.BAHttpLiterals import BAHttpLiterals


class BAForbiddenError(BACodedError, PermissionError): status = BAHttpLiterals.STATUS_FORBIDDEN
