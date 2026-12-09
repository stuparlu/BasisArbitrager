"""Who may see what: a normal user only touches their own watchlist, accounts and reports; an administrator may name any user.
Each function returns normally or raises PermissionError (the controller maps it to 403); unknown ids raise LookupError (404)."""
from ..repository.BAAccountsRepository import BAAccountsRepository as accounts
from ..repository.BAReportsRepository import BAReportsRepository as reports
from ..repository.BATriangularRepository import BATriangularRepository as triangles
from ..repository.BAWatchlistRepository import BAWatchlistRepository as watchlist
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BAForbiddenError
from ..common.constants.BAFieldConstants import BAFieldConstants


def scope(me, user_id):
    """The user id a list/create request acts for: the caller's own when none is named; naming someone else needs an administrator."""
    if user_id is None: return me.id
    if user_id != me.id and not me.is_admin: raise BAForbiddenError(BAErrorsConstants.errors.access.ownDataOnly)
    return user_id


def scope_list(me, user_id):
    """Like scope, but an administrator who names no user sees everyone's."""
    return user_id if me.is_admin else scope(me, user_id)


def _owner(me, owner):
    if owner != me.id and not me.is_admin: raise BAForbiddenError(BAErrorsConstants.errors.access.ownDataOnly)


def watch(me, wid):
    w = watchlist.get(wid)
    if w: _owner(me, w.user_id)


def account(me, aid):
    a = accounts.get(aid)
    if a: _owner(me, a.user_id)


def report(me, rid):
    r = reports.get(rid)
    if r: _owner(me, r[BAFieldConstants.USER_ID])


def triangle(me, tid):
    t = triangles.get(tid)
    if t: _owner(me, t.user_id)
