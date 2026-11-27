from fastapi import APIRouter

from ..dto import Settings
from ..service import collector as service

router = APIRouter(prefix="/api")


@router.get("/state")
def get_state(): return service.get_state()


@router.post("/settings")
def settings(s: Settings): return service.update_settings(s.collecting, s.interval_s, s.history_days)


@router.post("/refresh")
def refresh_now(): return service.refresh_now()
