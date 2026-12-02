from fastapi import APIRouter, Depends

from ..dto import WatchNew, WatchPatch
from ..service import access, dashboard, history, watchlist as service
from .deps import allowed, user

router = APIRouter(prefix="/api", dependencies=[Depends(user)])


@router.get("/watchlist")
def watchlist(user_id: int | None = None, me=Depends(user)): return service.list_watchlist(allowed(access.scope_list, me, user_id))


@router.post("/watchlist")
def add_watch(b: WatchNew, me=Depends(user)): return service.add_watch(allowed(access.scope, me, b.user_id), b.pair_id, b.exchange_ids, b.min_gap_bps)


@router.patch("/watchlist/{wid}")
def patch_watch(wid: int, b: WatchPatch, me=Depends(user)):
    allowed(access.watch, me, wid)
    return service.patch_watch(wid, b.exchange_ids, b.min_gap_bps, b.enabled)


@router.delete("/watchlist/{wid}")
def delete_watch(wid: int, me=Depends(user)):
    allowed(access.watch, me, wid)
    return service.delete_watch(wid)


@router.get("/dashboard")
def get_dashboard(user_id: int, me=Depends(user)): return dashboard.dashboard(allowed(access.scope, me, user_id))


@router.get("/history")
def get_history(watch_id: int, minutes: int = 60, points: int | None = None, from_ts: int | None = None, to_ts: int | None = None, me=Depends(user)):
    allowed(access.watch, me, watch_id)
    return history.history(watch_id, minutes, points, from_ts, to_ts)
