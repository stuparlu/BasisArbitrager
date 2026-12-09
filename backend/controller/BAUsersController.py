"""Accounts of the app. Administrators only: there is no self-registration, an admin creates users and sets their passwords."""
from fastapi import APIRouter, Depends

from ..dto.BAUsersPasswordDto import BAUsersPasswordDto
from ..dto.BAUsersNewDto import BAUsersNewDto
from ..dto.BAUsersPatchDto import BAUsersPatchDto
from ..service.BAUsersService import BAUsersService as service
from ..common.dependencies.BAControllerDependencies import admin
from ..common.constants.BARouteConstants import BARouteConstants
from ..common.constants.BAFieldConstants import BAFieldConstants

router = APIRouter(prefix=BARouteConstants.Users.PREFIX, dependencies=[Depends(admin)])


@router.get(BARouteConstants.Users.LIST)
def users(): return service.list_users()


@router.post(BARouteConstants.Users.CREATE)
def add_user(b: BAUsersNewDto): return service.add_user(b.username, b.email, b.password, b.is_admin)


@router.patch(BARouteConstants.Users.DETAIL)
def patch_user(uid: int, b: BAUsersPatchDto):
    sent = b.model_fields_set
    return service.update_user(uid, b.username, b.email if BAFieldConstants.EMAIL in sent else ..., b.is_admin, b.is_active)


@router.post(BARouteConstants.Users.PASSWORD)
def set_password(uid: int, b: BAUsersPasswordDto): return service.set_password(uid, b.new_password)


@router.delete(BARouteConstants.Users.DETAIL)
def delete_user(uid: int): return service.delete_user(uid)
