from fastapi import APIRouter

from ..dto import WatchNew, WatchPatch
from ..service import dashboard, history, watchlist as service

router = APIRouter(prefix="/api")


@router.get("/watchlist")
def watchlist(user_id: int | None = None): return service.list_watchlist(user_id)


@router.post("/watchlist")
def add_watch(b: WatchNew): return service.add_watch(b.user_id, b.pair_id, b.exchange_ids, b.min_gap_bps)


@router.patch("/watchlist/{wid}")
def patch_watch(wid: int, b: WatchPatch): return service.patch_watch(wid, b.exchange_ids, b.min_gap_bps, b.enabled)


@router.delete("/watchlist/{wid}")
def delete_watch(wid: int): return service.delete_watch(wid)


@router.get("/dashboard")
def get_dashboard(user_id: int): return dashboard.dashboard(user_id)


@router.get("/history")
def get_history(watch_id: int, minutes: int = 60, points: int | None = None): return history.history(watch_id, minutes, points)
