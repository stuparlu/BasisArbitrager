"""Domain errors raised by services/repositories -> HTTP status."""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


def register(app: FastAPI) -> None:
    @app.exception_handler(LookupError)
    def _not_found(_: Request, e: LookupError): return JSONResponse({"detail": str(e).strip("'\"")}, 404)

    @app.exception_handler(ValueError)
    def _bad_request(_: Request, e: ValueError): return JSONResponse({"detail": str(e)}, 400)

    @app.exception_handler(RuntimeError)
    def _upstream(_: Request, e: RuntimeError): return JSONResponse({"detail": str(e)}, 502)
