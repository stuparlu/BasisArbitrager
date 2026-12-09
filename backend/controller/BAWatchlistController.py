from fastapi import APIRouter, Depends

from ..dto.BAWatchlistNewDto import BAWatchlistNewDto
from ..dto.BAWatchlistPatchDto import BAWatchlistPatchDto
from ..service.BAAccessService import BAAccessService as access
from ..service.BADashboardService import BADashboardService as dashboard
from ..service.BAHistoryService import BAHistoryService as history
from ..service.BAWatchlistService import BAWatchlistService as service
from ..common.dependencies.BAControllerDependencies import allowed, user
from ..common.constants.BARouteConstants import BARouteConstants

router = APIRouter(prefix=BARouteConstants.Watchlist.PREFIX, dependencies=[Depends(user)])


@router.get(BARouteConstants.Watchlist.LIST)
def watchlist(user_id: int | None = None, me=Depends(user)): return service.list_watchlist(allowed(access.scope_list, me, user_id))


@router.post(BARouteConstants.Watchlist.CREATE)
def add_watch(b: BAWatchlistNewDto, me=Depends(user)): return service.add_watch(allowed(access.scope, me, b.user_id), b.pair_id, b.exchange_ids, b.min_gap_bps)


@router.patch(BARouteConstants.Watchlist.ITEM)
def patch_watch(wid: int, b: BAWatchlistPatchDto, me=Depends(user)):
    allowed(access.watch, me, wid)
    return service.patch_watch(wid, b.exchange_ids, b.min_gap_bps, b.enabled)


@router.delete(BARouteConstants.Watchlist.ITEM)
def delete_watch(wid: int, me=Depends(user)):
    allowed(access.watch, me, wid)
    return service.delete_watch(wid)


@router.get(BARouteConstants.Watchlist.DASHBOARD)
def get_dashboard(user_id: int, me=Depends(user)): return dashboard.dashboard(allowed(access.scope, me, user_id))


@router.get(BARouteConstants.Watchlist.HISTORY)
def get_history(watch_id: int, minutes: int = 60, points: int | None = None, from_ts: int | None = None, to_ts: int | None = None, me=Depends(user)):
    allowed(access.watch, me, watch_id)
    return history.history(watch_id, minutes, points, from_ts, to_ts)
