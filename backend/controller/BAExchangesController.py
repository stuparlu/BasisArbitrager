from fastapi import APIRouter, Depends

from ..dto.BAExchangesNewDto import BAExchangesNewDto
from ..dto.BAExchangesPatchDto import BAExchangesPatchDto
from ..service.BAExchangesService import BAExchangesService as service
from ..common.dependencies.BAControllerDependencies import admin_writes
from ..common.constants.BARouteConstants import BARouteConstants

router = APIRouter(prefix=BARouteConstants.Exchanges.PREFIX, dependencies=[Depends(admin_writes)])


@router.get(BARouteConstants.Exchanges.LIST)
def exchanges(): return service.list_exchanges()


@router.post(BARouteConstants.Exchanges.CREATE)
def add_exchange(b: BAExchangesNewDto): return service.add_exchange(b.name, b.kind, b.api_base, b.chain)


@router.patch(BARouteConstants.Exchanges.DETAIL)
def patch_exchange(eid: int, b: BAExchangesPatchDto): return service.patch_exchange(eid, b.enabled, b.api_base, b.kind, b.stream_enabled, b.chain)


@router.delete(BARouteConstants.Exchanges.DETAIL)
def delete_exchange(eid: int): return service.delete_exchange(eid)
