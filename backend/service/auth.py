"""Login, sessions and passwords (docs/auth.md). No self-registration: accounts are created by an admin (service/users.py).
Raises Unauthorized (401), Throttled (429); the controller turns them into HTTP errors."""
import time

from ..util import security
from ..engine import hub
from ..repository import auth as repo, settings, users as users_repo
from ..strings import T
from . import validation as v
from ..util.errors import BadRequest

# hash of a throw-away password: an unknown user costs the same time as a wrong password (no user enumeration by timing)
_DUMMY = None


class Unauthorized(Exception): pass


class Throttled(Exception):
    def __init__(self, retry_after): super().__init__(T.errors.auth.throttled); self.retry_after = retry_after


def _ms(): return int(time.time() * 1000)


def check_password(password):
    """ValueError unless the new password is acceptable (length from setting auth.password_min_len)."""
    n = settings.value("auth.password_min_len")
    if not isinstance(password, str) or len(password) < n: raise BadRequest(T.errors.auth.passwordShort, n=n)
    if len(password) > security.MAX_PASSWORD_CHARS: raise BadRequest(T.errors.auth.passwordLong)
    return password


def email(value):
    """None for empty, else a trimmed lowercase address with an @ (no verification: it is only a login name and a contact)."""
    if value is None or not str(value).strip(): return None
    e = v.text(str(value).lower(), T.errors.common.what.email, 200)
    local, _, domain = e.partition("@")
    if not local or "." not in domain or " " in e or domain.startswith(".") or domain.endswith("."): raise BadRequest(T.errors.auth.emailInvalid)
    return e


def _throttle(identifier, ip):
    """Raise Throttled when this user name or address failed too often inside the window."""
    n, window = settings.value("auth.max_failures"), settings.value("auth.lockout_window_s") * 1000
    now = _ms(); worst = 0
    for col, val in (("identifier", identifier), ("ip", ip)):
        if not val: continue
        ts = repo.failures(col, val, now - window)
        if len(ts) >= n: worst = max(worst, ts[len(ts) - n] + window - now)          # the failure that, once it ages out, frees one attempt
    if worst > 0: raise Throttled(max(1, -(-worst // 1000)))


def login(login_name, password, ip="", user_agent=""):
    """-> (token, user). The same Unauthorized for an unknown user, a wrong password and an inactive account."""
    global _DUMMY
    ident = (login_name or "").strip().lower()
    if not ident or not isinstance(password, str): raise Unauthorized(T.errors.auth.invalidCredentials)
    _throttle(ident, ip)
    row = repo.get_login(ident)
    if _DUMMY is None: _DUMMY = security.hash_password("dummy-password")
    ok = security.verify_password(password[:security.MAX_PASSWORD_CHARS], (row or {}).get("password_hash") or _DUMMY)
    if not (row and row["password_hash"] and ok and row["is_active"]):
        repo.record_attempt(ident, ip, False); raise Unauthorized(T.errors.auth.invalidCredentials)
    repo.clear_failures(ident); repo.record_attempt(ident, ip, True)
    token = security.new_token(); now = _ms()
    repo.create_session(row["id"], security.token_hash(token), now + int(settings.value("auth.session_max_days") * 86400_000), user_agent, ip)
    repo.touch_login(row["id"])
    _prune(now)
    return token, users_repo.get(row["id"])


def _prune(now):
    repo.prune_sessions(now - int(settings.value("auth.session_idle_h") * 3600_000), now)
    repo.prune_attempts(now - max(settings.value("auth.lockout_window_s") * 1000, 86400_000))


def session_user(token):
    """-> (user, session_id) for a live session, else None. Slides the idle timer (written at most once a minute)."""
    if not token: return None
    s = repo.find_session(security.token_hash(token))
    if not s: return None
    now = _ms()
    if s["expires_at"] < now or s["last_seen_at"] < now - int(settings.value("auth.session_idle_h") * 3600_000):
        repo.delete_session_id(s["id"]); return None
    u = users_repo.get(s["user_id"])
    if not u or not u.is_active: repo.delete_session_id(s["id"]); return None
    if now - s["last_seen_at"] > 60_000: repo.touch_session(s["id"], now)
    return u, s["id"]


def logout(token):
    if not token: return
    s = repo.find_session(security.token_hash(token))
    repo.delete_session(security.token_hash(token))
    if s: hub.drop_session(s["id"])                          # its open live connection ends with it


def change_password(user, session_id, current, new):
    """The user changes their own password: needs the current one; every other session of theirs ends."""
    if not security.verify_password(current if isinstance(current, str) else "", repo.get_hash(user.id) or _DUMMY or security.hash_password("x")):
        raise BadRequest(T.errors.auth.currentPasswordWrong)
    new = check_password(new)
    if new == current: raise BadRequest(T.errors.auth.passwordSame)
    repo.set_password(user.id, security.hash_password(new), False, keep_session=session_id)
    hub.drop_user(user.id, keep_session=session_id)          # the other sessions ended, so do their live connections
    return {"changed": True}
