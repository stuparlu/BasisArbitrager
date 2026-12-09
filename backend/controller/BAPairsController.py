"""Pairs and their markets (every market is validated against its exchange before saving)."""
from fastapi import APIRouter, Depends

from ..dto.BAPairsMarketNewDto import BAPairsMarketNewDto
from ..dto.BAPairsNewDto import BAPairsNewDto
from ..service.BAPairsService import BAPairsService as service
from ..common.dependencies.BAControllerDependencies import admin_writes
from ..common.constants.BARouteConstants import BARouteConstants

router = APIRouter(prefix=BARouteConstants.Pairs.PREFIX, dependencies=[Depends(admin_writes)])


@router.get(BARouteConstants.Pairs.LIST)
def pairs(): return service.list_pairs()


@router.post(BARouteConstants.Pairs.CREATE)
def add_pair(b: BAPairsNewDto): return service.add_pair(b.base, b.quote, [m.model_dump() for m in b.markets])


@router.delete(BARouteConstants.Pairs.DETAIL)
def delete_pair(pid: int): return service.delete_pair(pid)


@router.post(BARouteConstants.Pairs.MARKETS)
def add_market(pid: int, m: BAPairsMarketNewDto): return service.add_market(pid, m.model_dump())
