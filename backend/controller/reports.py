from fastapi import APIRouter, Depends

from ..dto import ReportNew
from ..service import access, reports as service
from .deps import allowed, user

router = APIRouter(prefix="/api/reports", dependencies=[Depends(user)])


@router.get("")
def list_reports(user_id: int | None = None, me=Depends(user)): return service.list_reports(allowed(access.scope_list, me, user_id))


@router.post("")
def create_report(b: ReportNew, me=Depends(user)): return service.create(allowed(access.scope, me, b.user_id), b.name, b.minutes, b.from_ts, b.to_ts, b.min_net_bps)


@router.get("/{rid}")
def get_report(rid: int, me=Depends(user)):
    allowed(access.report, me, rid)
    return service.get(rid)


@router.delete("/{rid}")
def delete_report(rid: int, me=Depends(user)):
    allowed(access.report, me, rid)
    return service.delete(rid)
