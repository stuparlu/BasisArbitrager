from fastapi import APIRouter, Depends, Query

from ..dto.BAEventsSeenDto import BAEventsSeenDto
from ..service.BAAccessService import BAAccessService as access
from ..service.BAEventsService import BAEventsService as service
from ..common.dependencies.BAControllerDependencies import allowed, user
from ..common.constants.BARouteConstants import BARouteConstants

router = APIRouter(prefix=BARouteConstants.Events.PREFIX, dependencies=[Depends(user)])


@router.get(BARouteConstants.Events.LIST)
def list_events(user_id: int | None = None, unread_only: bool = Query(False), limit: int = Query(200, ge=1, le=1000), me=Depends(user)):
    return service.list_events(allowed(access.scope_list, me, user_id), unread_only, limit)


@router.post(BARouteConstants.Events.SEEN)
def mark_seen(b: BAEventsSeenDto, me=Depends(user)):
    return service.mark_seen(allowed(access.scope, me, b.user_id))
