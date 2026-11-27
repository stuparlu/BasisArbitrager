"""Accounts and their credentials. Credential values are never returned, only key names."""
from fastapi import APIRouter

from ..dto import AccountNew, AccountPatch, CredsBody
from ..service import accounts as service

router = APIRouter(prefix="/api/accounts")


@router.get("")
def accounts(user_id: int | None = None): return service.list_accounts(user_id)


@router.post("")
def add_account(b: AccountNew): return service.add_account(b.user_id, b.exchange_id, b.label, b.is_demo)


@router.patch("/{aid}")
def patch_account(aid: int, b: AccountPatch): return service.patch_account(aid, b.label, b.is_demo, b.enabled)


@router.delete("/{aid}")
def delete_account(aid: int): return service.delete_account(aid)


@router.put("/{aid}/credentials")
def set_credentials(aid: int, b: CredsBody): return service.set_credentials(aid, b.credentials)


@router.delete("/{aid}/credentials/{key}")
def delete_credential(aid: int, key: str): return service.delete_credential(aid, key)


@router.post("/{aid}/test")
def test_account(aid: int):
    """Read-only connection check (Bybit: wallet balance)."""
    return service.test_connection(aid)
