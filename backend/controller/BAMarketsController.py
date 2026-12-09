from fastapi import APIRouter, Depends

from ..dto.BAMarketsPatchDto import BAMarketsPatchDto
from ..service.BABooksService import BABooksService as books
from ..service.BAHistoryService import BAHistoryService as history
from ..service.BAPairsService import BAPairsService as service
from ..common.dependencies.BAControllerDependencies import admin_writes
from ..common.constants.BARouteConstants import BARouteConstants

router = APIRouter(prefix=BARouteConstants.Markets.PREFIX, dependencies=[Depends(admin_writes)])


@router.patch(BARouteConstants.Markets.DETAIL)
def patch_market(mid: int, b: BAMarketsPatchDto): return service.patch_market(mid, b.fee_taker_bps, b.enabled, b.market_symbol)


@router.delete(BARouteConstants.Markets.DETAIL)
def delete_market(mid: int): return service.delete_market(mid)


@router.get(BARouteConstants.Markets.HISTORY)
def market_history(mid: int, minutes: int = 60, points: int | None = None): return history.market_history(mid, minutes, points)


@router.get(BARouteConstants.Markets.BOOK)
def market_book(mid: int, depth: int = 20):
    """Live order book (CEX, fetched on demand and cached for a few seconds) or the latest stored quote (DEX, no request to the venue). Nothing is stored."""
    return books.market_book(mid, depth)
