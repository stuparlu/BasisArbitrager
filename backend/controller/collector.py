from fastapi import APIRouter, Depends

from ..dto import CollectorSwitch
from ..service import collector as service
from .deps import admin_writes

router = APIRouter(prefix="/api", dependencies=[Depends(admin_writes)])


@router.get("/state")
def get_state(): return service.get_state()


@router.post("/collector")
def switch(s: CollectorSwitch): return service.switch(s.collecting)


@router.post("/refresh")
def refresh_now(): return service.refresh_now()
