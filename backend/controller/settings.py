from fastapi import APIRouter

from ..dto import SettingsPatch
from ..service import settings as service

router = APIRouter(prefix="/api/settings")


@router.get("")
def list_settings(): return service.list_settings()


@router.patch("")
def update_settings(b: SettingsPatch): return service.update(b.values)


@router.delete("/{key}")
def reset_setting(key: str): return service.reset(key)
