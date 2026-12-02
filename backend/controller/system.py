import os

from fastapi import APIRouter, Depends

from ..db import engine
from .deps import user

router = APIRouter(prefix="/api", dependencies=[Depends(user)])


@router.get("/info")
def info():
    """What is running: image version (env BASISARBITRAGER_VERSION, set at docker build time from build.env; 'dev' outside docker) and database engine."""
    return {"version": os.environ.get("BASISARBITRAGER_VERSION", "dev"), "engine": engine}


public = APIRouter(prefix="/api")


@public.get("/health")
def health():
    """Liveness for the docker HEALTHCHECK: public on purpose, answers without a session and touches nothing."""
    return {"ok": True}
