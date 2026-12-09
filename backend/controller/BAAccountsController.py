"""Accounts and their credentials. Credential values are never returned, only key names. A user sees only their own accounts."""
from fastapi import APIRouter, Depends

from ..dto.BAAccountsNewDto import BAAccountsNewDto
from ..dto.BAAccountsPatchDto import BAAccountsPatchDto
from ..dto.BAAccountsCredentialsDto import BAAccountsCredentialsDto
from ..service.BAAccessService import BAAccessService as access
from ..service.BAAccountsService import BAAccountsService as service
from ..common.dependencies.BAControllerDependencies import allowed, user
from ..common.constants.BARouteConstants import BARouteConstants

router = APIRouter(prefix=BARouteConstants.Accounts.PREFIX, dependencies=[Depends(user)])


@router.get(BARouteConstants.Accounts.LIST)
def accounts(user_id: int | None = None, me=Depends(user)): return service.list_accounts(allowed(access.scope_list, me, user_id))


@router.post(BARouteConstants.Accounts.CREATE)
def add_account(b: BAAccountsNewDto, me=Depends(user)): return service.add_account(allowed(access.scope, me, b.user_id), b.exchange_id, b.label, b.is_demo)


@router.patch(BARouteConstants.Accounts.DETAIL)
def patch_account(aid: int, b: BAAccountsPatchDto, me=Depends(user)):
    allowed(access.account, me, aid)
    return service.patch_account(aid, b.label, b.is_demo, b.enabled)


@router.delete(BARouteConstants.Accounts.DETAIL)
def delete_account(aid: int, me=Depends(user)):
    allowed(access.account, me, aid)
    return service.delete_account(aid)


@router.put(BARouteConstants.Accounts.CREDENTIALS)
def set_credentials(aid: int, b: BAAccountsCredentialsDto, me=Depends(user)):
    allowed(access.account, me, aid)
    return service.set_credentials(aid, b.credentials)


@router.delete(BARouteConstants.Accounts.CREDENTIAL)
def delete_credential(aid: int, key: str, me=Depends(user)):
    allowed(access.account, me, aid)
    return service.delete_credential(aid, key)


@router.post(BARouteConstants.Accounts.TEST)
def test_account(aid: int, me=Depends(user)):
    """Read-only connection check (Bybit: wallet balance)."""
    allowed(access.account, me, aid)
    return service.test_connection(aid)
