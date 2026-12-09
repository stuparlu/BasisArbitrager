from fastapi import APIRouter, Depends

from ..dto.BASettingsPatchDto import BASettingsPatchDto
from ..service.BASettingsService import BASettingsService as service
from ..common.dependencies.BAControllerDependencies import admin_writes
from ..common.constants.BARouteConstants import BARouteConstants

router = APIRouter(prefix=BARouteConstants.Settings.PREFIX, dependencies=[Depends(admin_writes)])


@router.get(BARouteConstants.Settings.LIST)
def list_settings(): return service.list_settings()


@router.patch(BARouteConstants.Settings.UPDATE)
def update_settings(b: BASettingsPatchDto): return service.update(b.values)


@router.delete(BARouteConstants.Settings.RESET)
def reset_setting(key: str): return service.reset(key)
