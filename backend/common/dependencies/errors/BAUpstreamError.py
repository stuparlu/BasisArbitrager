"""502 — a third party (an exchange or a DEX API) failed or answered something unusable (a RuntimeError)."""
from .BACodedError import BACodedError
from ...literals.BAHttpLiterals import BAHttpLiterals


class BAUpstreamError(BACodedError, RuntimeError): status = BAHttpLiterals.STATUS_BAD_GATEWAY
