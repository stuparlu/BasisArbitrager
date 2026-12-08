from fastapi import APIRouter, Depends, Query

from ..dto import EventsSeen
from ..service import access, events as service
from .deps import allowed, user

router = APIRouter(prefix="/api/events", dependencies=[Depends(user)])


@router.get("")
def list_events(user_id: int | None = None, unread_only: bool = Query(False), limit: int = Query(200, ge=1, le=1000), me=Depends(user)):
    return service.list_events(allowed(access.scope_list, me, user_id), unread_only, limit)


@router.post("/seen")
def mark_seen(b: EventsSeen, me=Depends(user)):
    return service.mark_seen(allowed(access.scope, me, b.user_id))
