from fastapi import APIRouter, Depends

from ..dto.BACollectorSwitchDto import BACollectorSwitchDto
from ..dto.BAFeedSwitchDto import BAFeedSwitchDto
from ..service.BACollectorService import BACollectorService as service
from ..common.dependencies.BAControllerDependencies import admin_writes
from ..common.constants.BARouteConstants import BARouteConstants

router = APIRouter(prefix=BARouteConstants.Collector.PREFIX, dependencies=[Depends(admin_writes)])


@router.get(BARouteConstants.Collector.STATE)
def get_state(): return service.get_state()


@router.post(BARouteConstants.Collector.SWITCH)
def switch(s: BACollectorSwitchDto): return service.switch(s.collecting)


@router.post(BARouteConstants.Collector.FEEDS)
def switch_feeds(s: BAFeedSwitchDto): return service.switch_feeds(s.enabled)


@router.post(BARouteConstants.Collector.REFRESH)
def refresh_now(): return service.refresh_now()
