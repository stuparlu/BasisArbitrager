from fastapi import APIRouter, Depends

from ..dto.BAReportsNewDto import BAReportsNewDto
from ..service.BAAccessService import BAAccessService as access
from ..service.BAReportsService import BAReportsService as service
from ..common.dependencies.BAControllerDependencies import allowed, user
from ..common.constants.BARouteConstants import BARouteConstants

router = APIRouter(prefix=BARouteConstants.Reports.PREFIX, dependencies=[Depends(user)])


@router.get(BARouteConstants.Reports.LIST)
def list_reports(user_id: int | None = None, me=Depends(user)): return service.list_reports(allowed(access.scope_list, me, user_id))


@router.post(BARouteConstants.Reports.CREATE)
def create_report(b: BAReportsNewDto, me=Depends(user)): return service.create(allowed(access.scope, me, b.user_id), b.name, b.minutes, b.from_ts, b.to_ts, b.min_net_bps)


@router.get(BARouteConstants.Reports.DETAIL)
def get_report(rid: int, me=Depends(user)):
    allowed(access.report, me, rid)
    return service.get(rid)


@router.delete(BARouteConstants.Reports.DETAIL)
def delete_report(rid: int, me=Depends(user)):
    allowed(access.report, me, rid)
    return service.delete(rid)
