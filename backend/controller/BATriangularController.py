from fastapi import APIRouter, Depends

from ..dto.BATriangularNewDto import BATriangularNewDto
from ..dto.BATriangularPatchDto import BATriangularPatchDto
from ..service import BAAccessService as access
from ..service import BATriangularService as service
from ..common.dependencies.BAControllerDependencies import allowed, user
from ..common.constants.BARouteConstants import BARouteConstants

router = APIRouter(prefix=BARouteConstants.Triangular.PREFIX, dependencies=[Depends(user)])


@router.get(BARouteConstants.Triangular.LIST)
def watches(user_id: int | None = None, me=Depends(user)): return service.list_watches(allowed(access.scope_list, me, user_id))


@router.get(BARouteConstants.Triangular.EXCHANGES)
def exchange_options(): return service.exchange_options()


@router.post(BARouteConstants.Triangular.CREATE)
def add_watch(b: BATriangularNewDto, me=Depends(user)): return service.add_watch(allowed(access.scope, me, b.user_id), b.exchange_id, b.market_ids, b.min_net_bps)


@router.get(BARouteConstants.Triangular.HISTORY)
def history(tid: int, minutes: int = 1440, points: int | None = None, from_ts: int | None = None, to_ts: int | None = None, me=Depends(user)):
    allowed(access.triangle, me, tid)
    return service.history(tid, minutes, points, from_ts, to_ts)


@router.patch(BARouteConstants.Triangular.DETAIL)
def patch_watch(tid: int, b: BATriangularPatchDto, me=Depends(user)):
    allowed(access.triangle, me, tid)
    return service.patch_watch(tid, b.min_net_bps, b.enabled)


@router.delete(BARouteConstants.Triangular.DETAIL)
def delete_watch(tid: int, me=Depends(user)):
    allowed(access.triangle, me, tid)
    return service.delete_watch(tid)
