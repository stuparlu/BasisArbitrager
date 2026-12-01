"""Pairs and their markets (every market is validated against its exchange before saving)."""
from fastapi import APIRouter, Depends

from ..dto import MarketNew, PairNew
from ..service import pairs as service
from .deps import admin_writes

router = APIRouter(prefix="/api/pairs", dependencies=[Depends(admin_writes)])


@router.get("")
def pairs(): return service.list_pairs()


@router.post("")
def add_pair(b: PairNew): return service.add_pair(b.base, b.quote, [m.model_dump() for m in b.markets])


@router.delete("/{pid}")
def delete_pair(pid: int): return service.delete_pair(pid)


@router.post("/{pid}/markets")
def add_market(pid: int, m: MarketNew): return service.add_market(pid, m.model_dump())
