from fastapi import APIRouter, Depends

from ..dto.BATokensNewDto import BATokensNewDto
from ..dto.BATokensPatchDto import BATokensPatchDto
from ..service.BATokensService import BATokensService as service
from ..common.dependencies.BAControllerDependencies import admin_writes
from ..common.constants.BARouteConstants import BARouteConstants

router = APIRouter(prefix=BARouteConstants.Tokens.PREFIX, dependencies=[Depends(admin_writes)])


@router.get(BARouteConstants.Tokens.LIST)
def tokens(): return service.list_tokens()


@router.post(BARouteConstants.Tokens.CREATE)
def add_token(b: BATokensNewDto): return service.add_token(b.chain, b.address, b.exchange_id)


@router.patch(BARouteConstants.Tokens.DETAIL)
def patch_token(tid: int, b: BATokensPatchDto): return service.patch_token(tid, b.enabled)


@router.delete(BARouteConstants.Tokens.DETAIL)
def delete_token(tid: int): return service.delete_token(tid)
