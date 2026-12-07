from fastapi import APIRouter, Depends

from ..dto import MarketPatch
from ..service import books, history, pairs as service
from .deps import admin_writes

router = APIRouter(prefix="/api/markets", dependencies=[Depends(admin_writes)])


@router.patch("/{mid}")
def patch_market(mid: int, b: MarketPatch): return service.patch_market(mid, b.fee_taker_bps, b.enabled, b.market_symbol)


@router.delete("/{mid}")
def delete_market(mid: int): return service.delete_market(mid)


@router.get("/{mid}/history")
def market_history(mid: int, minutes: int = 60, points: int | None = None): return history.market_history(mid, minutes, points)


@router.get("/{mid}/book")
def market_book(mid: int, depth: int = 20):
    """Live order book (CEX, fetched on demand and cached for a few seconds) or the latest stored quote (DEX, no request to the venue). Nothing is stored."""
    return books.market_book(mid, depth)
