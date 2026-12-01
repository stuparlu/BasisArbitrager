from fastapi import APIRouter, Depends

from ..dto import SettingsPatch
from ..service import settings as service
from .deps import admin_writes

router = APIRouter(prefix="/api/settings", dependencies=[Depends(admin_writes)])


@router.get("")
def list_settings(): return service.list_settings()


@router.patch("")
def update_settings(b: SettingsPatch): return service.update(b.values)


@router.delete("/{key}")
def reset_setting(key: str): return service.reset(key)
