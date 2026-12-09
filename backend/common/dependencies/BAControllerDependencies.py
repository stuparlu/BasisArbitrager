"""Authentication dependencies. Every router (except auth login) declares one of them in its APIRouter(dependencies=[...]), so a new
route cannot become public by accident:
  user          any logged-in user whose password is not marked 'must change'
  admin_writes  like user, but anything other than GET needs an administrator (exchanges, pairs, markets, settings, collector)
  admin         administrators only (users, database)
  session_only  a logged-in user even if they must still change the password (only /api/auth/*)
The live websocket (controller/BAWebSocketsController.py) is the one public-looking route that guards itself.
Status codes: 401 not logged in, 403 not allowed (or password change pending), 429 too many logins."""
from fastapi import Depends, Request

from ...engine import hub, scheduler
from ...service.BAAuthenticationService import BAAuthenticationService as auth
from ...common.constants.BAErrorsConstants import BAErrorsConstants

from ...common.dependencies.errors import BAHttpError
from ...common.constants.BAFieldConstants import BAFieldConstants
from ...common.constants.BAHttpConstants import BAHttpConstants
from ...common.constants.BAPatternConstants import BAPatternConstants

COOKIE = BAFieldConstants.TH_SESSION


def session_only(request: Request):
    r = auth.session_user(request.cookies.get(COOKIE))
    if not r: raise BAHttpError(401, BAErrorsConstants.errors.auth.notLoggedIn)
    request.state.session_id = r[1]
    return r[0]


def announce(request: Request):
    """After a SUCCESSFUL write (the endpoint raised nothing): tell the open browser tabs what was edited so they reload it and the pushed
    dashboard/state are recomputed. Runs for every router that uses `user` (so every data route), never for /api/auth/*."""
    yield
    if request.method not in (BAHttpConstants.METHOD_GET, BAHttpConstants.METHOD_HEAD, BAHttpConstants.METHOD_OPTIONS): hub.changed(request.url.path.split(BAPatternConstants.SLASH)[2]); scheduler.resync()          # open tabs reload what changed; the watched markets are reloaded and the exchange feeds re-plan


def user(u=Depends(session_only), _=Depends(announce)):
    if u.must_change_password: raise BAHttpError(403, BAErrorsConstants.errors.auth.passwordChange)
    return u


def admin(u=Depends(user)):
    if not u.is_admin: raise BAHttpError(403, BAErrorsConstants.errors.auth.adminOnly)
    return u


def admin_writes(request: Request, u=Depends(user)):
    if request.method not in (BAHttpConstants.METHOD_GET, BAHttpConstants.METHOD_HEAD) and not u.is_admin: raise BAHttpError(403, BAErrorsConstants.errors.auth.adminOnly)
    return u


def allowed(check, *args):
    """Run a service.access check; a PermissionError is answered with 403 by the app (unknown ids stay LookupError -> 404)."""
    return check(*args)


def client_ip(request: Request):
    """Address as nginx saw it (its X-Forwarded-For holds exactly one value), else the socket peer. Only feeds the login throttle."""
    xff = request.headers.get(BAHttpConstants.HEADER_X_FORWARDED_FOR, BAPatternConstants.EMPTY).split(BAPatternConstants.COMMA)[-1].strip()
    return xff or (request.client.host if request.client else BAPatternConstants.EMPTY)
