"""Domain errors raised by services/repositories -> HTTP status, in one place with the error classes they map.
A coded error answers with its key and parameters as well as the plain text; anything else answers the text only."""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .BACodedError import BACodedError
from .BAHttpError import BAHttpError
from ...constants.BAFieldConstants import BAFieldConstants
from ...constants.BAPatternConstants import BAPatternConstants
from ...literals.BAHttpLiterals import BAHttpLiterals


def _answer(e, status):
    if isinstance(e, BACodedError): return JSONResponse(e.body(), status, getattr(e, BAFieldConstants.HEADERS, None) or None)
    return JSONResponse({BAFieldConstants.DETAIL: str(e)}, status)


def register(app: FastAPI) -> None:
    @app.exception_handler(BAHttpError)
    def _http(_: Request, e: BAHttpError): return _answer(e, e.status)

    @app.exception_handler(PermissionError)
    def _forbidden(_: Request, e: PermissionError): return _answer(e, BAHttpLiterals.STATUS_FORBIDDEN)

    @app.exception_handler(LookupError)
    def _not_found(_: Request, e: LookupError): return _answer(e, BAHttpLiterals.STATUS_NOT_FOUND) if isinstance(e, BACodedError) else JSONResponse({BAFieldConstants.DETAIL: str(e).strip(BAPatternConstants.QUOTE_CHARS)}, BAHttpLiterals.STATUS_NOT_FOUND)

    @app.exception_handler(ValueError)
    def _bad_request(_: Request, e: ValueError): return _answer(e, BAHttpLiterals.STATUS_BAD_REQUEST)

    @app.exception_handler(RuntimeError)
    def _upstream(_: Request, e: RuntimeError): return _answer(e, BAHttpLiterals.STATUS_BAD_GATEWAY)
