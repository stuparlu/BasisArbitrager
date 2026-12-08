"""Domain errors raised by services/repositories -> HTTP status. A Coded error (util/errors.py) answers with its key and parameters as well as the plain text."""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ..util.errors import Coded, HttpError


def _answer(e, status):
    if isinstance(e, Coded): return JSONResponse(e.body(), status, getattr(e, "headers", None) or None)
    return JSONResponse({"detail": str(e)}, status)


def register(app: FastAPI) -> None:
    @app.exception_handler(HttpError)
    def _http(_: Request, e: HttpError): return _answer(e, e.status)

    @app.exception_handler(PermissionError)
    def _forbidden(_: Request, e: PermissionError): return _answer(e, 403)

    @app.exception_handler(LookupError)
    def _not_found(_: Request, e: LookupError): return _answer(e, 404) if isinstance(e, Coded) else JSONResponse({"detail": str(e).strip("'\"")}, 404)

    @app.exception_handler(ValueError)
    def _bad_request(_: Request, e: ValueError): return _answer(e, 400)

    @app.exception_handler(RuntimeError)
    def _upstream(_: Request, e: RuntimeError): return _answer(e, 502)
