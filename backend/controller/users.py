from fastapi import APIRouter

from ..dto import NameBody
from ..service import users as service

router = APIRouter(prefix="/api/users")


@router.get("")
def users(): return service.list_users()


@router.post("")
def add_user(b: NameBody): return service.add_user(b.name)


@router.patch("/{uid}")
def rename_user(uid: int, b: NameBody): return service.rename_user(uid, b.name)


@router.delete("/{uid}")
def delete_user(uid: int): return service.delete_user(uid)
