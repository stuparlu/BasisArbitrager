"""Authentication dependencies. Every router (except auth login) declares one of them in its APIRouter(dependencies=[...]), so a new
route cannot become public by accident:
  user          any logged-in user whose password is not marked 'must change'
  admin_writes  like user, but anything other than GET needs an administrator (exchanges, pairs, markets, settings, collector)
  admin         administrators only (users, database)
  session_only  a logged-in user even if they must still change the password (only /api/auth/*)
The live websocket (controller/ws.py) is the one public-looking route that guards itself.
Status codes: 401 not logged in, 403 not allowed (or password change pending), 429 too many logins."""
from fastapi import Depends, HTTPException, Request

from ..engine import hub, scheduler
from ..service import auth

COOKIE = "th_session"


def session_only(request: Request):
    r = auth.session_user(request.cookies.get(COOKIE))
    if not r: raise HTTPException(401, "not logged in")
    request.state.session_id = r[1]
    return r[0]


def announce(request: Request):
    """After a SUCCESSFUL write (the endpoint raised nothing): tell the open browser tabs what was edited so they reload it and the pushed
    dashboard/state are recomputed. Runs for every router that uses `user` (so every data route), never for /api/auth/*."""
    yield
    if request.method not in ("GET", "HEAD", "OPTIONS"): hub.changed(request.url.path.split("/")[2]); scheduler.resync()          # open tabs reload what changed; the watched markets are reloaded and the exchange feeds re-plan


def user(u=Depends(session_only), _=Depends(announce)):
    if u.must_change_password: raise HTTPException(403, "password change required")
    return u


def admin(u=Depends(user)):
    if not u.is_admin: raise HTTPException(403, "administrator only")
    return u


def admin_writes(request: Request, u=Depends(user)):
    if request.method not in ("GET", "HEAD") and not u.is_admin: raise HTTPException(403, "administrator only")
    return u


def allowed(check, *args):
    """Run a service.access check; PermissionError -> 403 (unknown ids stay LookupError -> 404 in the app)."""
    try: return check(*args)
    except PermissionError as e: raise HTTPException(403, str(e))


def client_ip(request: Request):
    """Address as nginx saw it (its X-Forwarded-For holds exactly one value), else the socket peer. Only feeds the login throttle."""
    xff = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
    return xff or (request.client.host if request.client else "")
