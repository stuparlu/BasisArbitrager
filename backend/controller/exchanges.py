from fastapi import APIRouter

from ..dto import ExchangeNew, ExchangePatch
from ..service import exchanges as service

router = APIRouter(prefix="/api/exchanges")


@router.get("")
def exchanges(): return service.list_exchanges()


@router.post("")
def add_exchange(b: ExchangeNew): return service.add_exchange(b.name, b.kind, b.api_base)


@router.patch("/{eid}")
def patch_exchange(eid: int, b: ExchangePatch): return service.patch_exchange(eid, b.enabled, b.api_base, b.kind)


@router.delete("/{eid}")
def delete_exchange(eid: int): return service.delete_exchange(eid)
