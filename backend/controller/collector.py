from fastapi import APIRouter

from ..dto import CollectorSwitch
from ..service import collector as service

router = APIRouter(prefix="/api")


@router.get("/state")
def get_state(): return service.get_state()


@router.post("/collector")
def switch(s: CollectorSwitch): return service.switch(s.collecting)


@router.post("/refresh")
def refresh_now(): return service.refresh_now()
