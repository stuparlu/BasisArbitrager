"""FastAPI backend for BasisArbitrager. Start with ./start.sh (project root); UI at /, JSON API at /api/*, docs at /docs.
Layers: controller (HTTP) -> service (rules) -> repository (SQL, via db) ; engine = collector + exchange adapters. Read-only toward exchanges."""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import db
from .controller import ROUTERS
from .engine import collector
from .repository import bootstrap

ROOT = Path(__file__).resolve().parent.parent


@asynccontextmanager
async def lifespan(app):
    db.init(); bootstrap.seed_defaults()      # create missing tables, default user + exchanges
    collector.start()                         # thread starts idle: quotes are fetched only after POST /api/settings {"collecting": true}
    yield
    collector.stop()


app = FastAPI(title="BasisArbitrager", lifespan=lifespan)

# domain errors raised by services/repositories -> HTTP status
@app.exception_handler(LookupError)
def _not_found(_: Request, e: LookupError): return JSONResponse({"detail": str(e).strip("'\"")}, 404)

@app.exception_handler(ValueError)
def _bad_request(_: Request, e: ValueError): return JSONResponse({"detail": str(e)}, 400)

@app.exception_handler(RuntimeError)
def _upstream(_: Request, e: RuntimeError): return JSONResponse({"detail": str(e)}, 502)


for r in ROUTERS: app.include_router(r)


@app.get("/")
def index(): return FileResponse(ROOT / "frontend" / "index.html", headers={"Cache-Control": "no-store"})


app.mount("/static", StaticFiles(directory=ROOT / "frontend"), name="static")
