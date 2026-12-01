from fastapi import APIRouter

from ..dto import ReportNew
from ..service import reports as service

router = APIRouter(prefix="/api/reports")


@router.get("")
def list_reports(user_id: int | None = None): return service.list_reports(user_id)


@router.post("")
def create_report(b: ReportNew): return service.create(b.user_id, b.name, b.minutes, b.from_ts, b.to_ts, b.min_net_bps)


@router.get("/{rid}")
def get_report(rid: int): return service.get(rid)


@router.delete("/{rid}")
def delete_report(rid: int): return service.delete(rid)
