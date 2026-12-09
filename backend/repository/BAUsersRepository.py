"""users + user_auth (1:1 login data). A user without a user_auth row (loaded by hand) reads as inactive, without password, not admin."""
from ..database import IntegrityError, tx
from ..entity import User
from .BARepositoryUtil import need, now
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BABadRequestError
from ..common.constants.BADatabaseConstants import BADatabaseConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BASqlConstants import BASqlConstants

_SQL = BASqlConstants.SELECT_USERS_WITH_AUTH


def list_all():
    with tx() as c: return [User.from_row(r) for r in c.execute(_SQL + BASqlConstants.ORDER_6)]


def get(uid):
    with tx() as c:
        r = c.execute(_SQL + BASqlConstants.WHERE_8, (uid,)).fetchone()
        return User.from_row(r) if r else None


def _last_admin_guard(c):
    """Called AFTER a change inside the transaction: raising rolls it back. At least one active administrator must remain."""
    if not c.execute(BASqlConstants.SELECT_USER_AUTH_FILTERED_2).fetchone():
        raise BABadRequestError(BAErrorsConstants.errors.users.lastAdmin)


def _taken(e, username, email):
    msg = str(e)
    return BABadRequestError(BAErrorsConstants.errors.users.emailTaken, email=email) if BAFieldConstants.EMAIL in msg else BABadRequestError(BAErrorsConstants.errors.users.usernameTaken, username=username)


def add(username, email=None, password_hash=None, is_admin=False, must_change=False):
    with tx() as c:
        try:
            i = c.execute(BASqlConstants.INSERT_USERS, (username, now())).lastrowid
            c.execute(BASqlConstants.INSERT_USER_AUTH,
                      (i, email, password_hash, int(is_admin), int(must_change), now() if password_hash else None))
        except IntegrityError as e: raise _taken(e, username, email)
    return get(i)


def update(uid, username=None, email=..., is_admin=None, is_active=None):
    """Only the given fields change (email=... means 'leave', None clears it). Refuses to remove the last active administrator."""
    with tx() as c:
        need(c, BADatabaseConstants.TABLE_USERS, uid)
        c.execute(BASqlConstants.INSERT_USER_AUTH_BY_USER_EXISTS, (uid, uid))
        try:
            if username is not None: c.execute(BASqlConstants.UPDATE_USERS_BY_ID, (username, uid))
            if email is not ...: c.execute(BASqlConstants.UPDATE_USER_AUTH_BY_USER, (email, uid))
            if is_admin is not None: c.execute(BASqlConstants.UPDATE_USER_AUTH_BY_USER_4, (int(is_admin), uid))
            if is_active is not None: c.execute(BASqlConstants.UPDATE_USER_AUTH_BY_USER_2, (int(is_active), uid))
        except IntegrityError as e: raise _taken(e, username, email if email is not ... else None)
        _last_admin_guard(c)
        if is_active is False: c.execute(BASqlConstants.DELETE_SESSIONS_BY_USER, (uid,))


def delete(uid):
    with tx() as c:
        need(c, BADatabaseConstants.TABLE_USERS, uid); c.execute(BASqlConstants.DELETE_USERS_BY_ID, (uid,))
        _last_admin_guard(c)
