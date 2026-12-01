import os

from fastapi import APIRouter

from ..db import engine

router = APIRouter(prefix="/api")


@router.get("/info")
def info():
    """What is running: image version (env TRADE_HYDRA_VERSION, set at docker build time from build.env; 'dev' outside docker) and database engine."""
    return {"version": os.environ.get("TRADE_HYDRA_VERSION", "dev"), "engine": engine}
