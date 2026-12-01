from fastapi import APIRouter

from ..dto import UsernameBody
from ..service import users as service

router = APIRouter(prefix="/api/users")


@router.get("")
def users(): return service.list_users()


@router.post("")
def add_user(b: UsernameBody): return service.add_user(b.username)


@router.patch("/{uid}")
def rename_user(uid: int, b: UsernameBody): return service.rename_user(uid, b.username)


@router.delete("/{uid}")
def delete_user(uid: int): return service.delete_user(uid)
