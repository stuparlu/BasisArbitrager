"""FastAPI backend for BasisArbitrager: JSON API at /api/*, docs at /docs. The UI is served by the frontend image (nginx).
Layers: controller (HTTP) -> service (rules) -> repository (SQL, via db) ; engine = collector + exchange adapters. Read-only toward exchanges."""
from fastapi import FastAPI

from .controller import ROUTERS, errors
from .engine.lifespan import lifespan

app = FastAPI(title="BasisArbitrager", lifespan=lifespan)
errors.register(app)
for r in ROUTERS: app.include_router(r)
