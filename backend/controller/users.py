"""Accounts of the app. Administrators only: there is no self-registration, an admin creates users and sets their passwords."""
from fastapi import APIRouter, Depends

from ..dto import SetPasswordBody, UserNew, UserPatch
from ..service import users as service
from .deps import admin

router = APIRouter(prefix="/api/users", dependencies=[Depends(admin)])


@router.get("")
def users(): return service.list_users()


@router.post("")
def add_user(b: UserNew): return service.add_user(b.username, b.email, b.password, b.is_admin)


@router.patch("/{uid}")
def patch_user(uid: int, b: UserPatch):
    sent = b.model_fields_set
    return service.update_user(uid, b.username, b.email if "email" in sent else ..., b.is_admin, b.is_active)


@router.post("/{uid}/password")
def set_password(uid: int, b: SetPasswordBody): return service.set_password(uid, b.new_password)


@router.delete("/{uid}")
def delete_user(uid: int): return service.delete_user(uid)
