from fastapi import APIRouter, Depends

from ..dto import TokenNew, TokenPatch
from ..service import tokens as service
from .deps import admin_writes

router = APIRouter(prefix="/api/tokens", dependencies=[Depends(admin_writes)])


@router.get("")
def tokens(): return service.list_tokens()


@router.post("")
def add_token(b: TokenNew): return service.add_token(b.chain, b.address, b.exchange_id)


@router.patch("/{tid}")
def patch_token(tid: int, b: TokenPatch): return service.patch_token(tid, b.enabled)


@router.delete("/{tid}")
def delete_token(tid: int): return service.delete_token(tid)
