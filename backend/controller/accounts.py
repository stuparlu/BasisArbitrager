"""Accounts and their credentials. Credential values are never returned, only key names. A user sees only their own accounts."""
from fastapi import APIRouter, Depends

from ..dto import AccountNew, AccountPatch, CredsBody
from ..service import access, accounts as service
from .deps import allowed, user

router = APIRouter(prefix="/api/accounts", dependencies=[Depends(user)])


@router.get("")
def accounts(user_id: int | None = None, me=Depends(user)): return service.list_accounts(allowed(access.scope_list, me, user_id))


@router.post("")
def add_account(b: AccountNew, me=Depends(user)): return service.add_account(allowed(access.scope, me, b.user_id), b.exchange_id, b.label, b.is_demo)


@router.patch("/{aid}")
def patch_account(aid: int, b: AccountPatch, me=Depends(user)):
    allowed(access.account, me, aid)
    return service.patch_account(aid, b.label, b.is_demo, b.enabled)


@router.delete("/{aid}")
def delete_account(aid: int, me=Depends(user)):
    allowed(access.account, me, aid)
    return service.delete_account(aid)


@router.put("/{aid}/credentials")
def set_credentials(aid: int, b: CredsBody, me=Depends(user)):
    allowed(access.account, me, aid)
    return service.set_credentials(aid, b.credentials)


@router.delete("/{aid}/credentials/{key}")
def delete_credential(aid: int, key: str, me=Depends(user)):
    allowed(access.account, me, aid)
    return service.delete_credential(aid, key)


@router.post("/{aid}/test")
def test_account(aid: int, me=Depends(user)):
    """Read-only connection check (Bybit: wallet balance)."""
    allowed(access.account, me, aid)
    return service.test_connection(aid)
