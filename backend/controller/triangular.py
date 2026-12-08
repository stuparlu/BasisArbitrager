from fastapi import APIRouter, Depends

from ..dto import TriangleNew, TrianglePatch
from ..service import access, triangular as service
from .deps import allowed, user

router = APIRouter(prefix="/api/triangular", dependencies=[Depends(user)])


@router.get("")
def watches(user_id: int | None = None, me=Depends(user)): return service.list_watches(allowed(access.scope_list, me, user_id))


@router.get("/exchanges")
def exchange_options(): return service.exchange_options()


@router.post("")
def add_watch(b: TriangleNew, me=Depends(user)): return service.add_watch(allowed(access.scope, me, b.user_id), b.exchange_id, b.market_ids, b.min_net_bps)


@router.get("/{tid}/history")
def history(tid: int, minutes: int = 1440, me=Depends(user)):
    allowed(access.triangle, me, tid)
    return service.history(tid, minutes)


@router.patch("/{tid}")
def patch_watch(tid: int, b: TrianglePatch, me=Depends(user)):
    allowed(access.triangle, me, tid)
    return service.patch_watch(tid, b.min_net_bps, b.enabled)


@router.delete("/{tid}")
def delete_watch(tid: int, me=Depends(user)):
    allowed(access.triangle, me, tid)
    return service.delete_watch(tid)
