"""Notifiers (admin) and the logged-in user's own entries (every user). Admin routes need an administrator; the `mine` router
is for any logged-in user: the enabled notifiers (id, name, service) and the addresses that user added."""
from fastapi import APIRouter, Depends

from ..dto.BANotifiersNewDto import BANotifiersNewDto
from ..dto.BANotifiersPatchDto import BANotifiersPatchDto
from ..dto.BANotifiersConfigDto import BANotifiersConfigDto
from ..dto.BANotifiersEntryDto import BANotifiersEntryDto
from ..service import BANotifiersService as service
from ..common.dependencies.BAControllerDependencies import admin, user
from ..common.constants.BARouteConstants import BARouteConstants

router = APIRouter(prefix=BARouteConstants.Notifiers.PREFIX, dependencies=[Depends(admin)])
mine = APIRouter(prefix=BARouteConstants.Notifiers.PREFIX, dependencies=[Depends(user)])


@router.get(BARouteConstants.Notifiers.LIST)
def notifiers(): return service.list_notifiers()


@router.get(BARouteConstants.Notifiers.SERVICES)
def notifier_services(): return service.services()


@router.post(BARouteConstants.Notifiers.CREATE)
def add_notifier(b: BANotifiersNewDto): return service.add_notifier(b.name, b.service, b.config)


@router.patch(BARouteConstants.Notifiers.DETAIL)
def patch_notifier(nid: int, b: BANotifiersPatchDto): return service.patch_notifier(nid, b.name, b.enabled)


@router.delete(BARouteConstants.Notifiers.DETAIL)
def delete_notifier(nid: int): return service.delete_notifier(nid)


@router.put(BARouteConstants.Notifiers.CONFIG)
def set_config(nid: int, b: BANotifiersConfigDto): return service.set_config(nid, b.config)


@router.post(BARouteConstants.Notifiers.TEST)
def test_notifier(nid: int): return service.test_notifier(nid)


@mine.get(BARouteConstants.Notifiers.MINE)
def my_notifiers(me=Depends(user)): return service.mine(me.id)


@mine.post(BARouteConstants.Notifiers.MINE)
def add_entry(b: BANotifiersEntryDto, me=Depends(user)): return service.add_entry(me.id, b.notifier_id, b.address)


@mine.delete(BARouteConstants.Notifiers.MINE_ENTRY)
def delete_entry(eid: int, me=Depends(user)): return service.delete_entry(me.id, eid)
