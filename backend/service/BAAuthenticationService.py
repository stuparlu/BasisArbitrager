"""Login, sessions and passwords (docs/auth.md). No self-registration: accounts are created by an admin (service/users.py).
Raises Unauthorized (401), Throttled (429); the controller turns them into HTTP errors."""
import time

from ..common.security.BAPasswordHasher import BAPasswordHasher
from ..common.literals.BASecurityLiterals import BASecurityLiterals
from ..engine import hub
from ..repository import BAAuthenticationRepository as repo
from ..repository import BASettingsRepository as settings
from ..repository import BAUsersRepository as users_repo
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from . import BAValidationService as v
from ..common.dependencies.errors import BABadRequestError
from ..common.constants.BASettingKeyConstants import BASettingKeyConstants
from ..common.constants.BAEnvironmentConstants import BAEnvironmentConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BALogConstants import BALogConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.logger import BALogger

log = BALogger(__name__.rsplit(BAPatternConstants.DOT, 1)[-1])          # the caller column: this module (= the class) name

# hash of a throw-away password: an unknown user costs the same time as a wrong password (no user enumeration by timing)
_DUMMY = None


class Unauthorized(Exception): pass


class Throttled(Exception):
    def __init__(self, retry_after): super().__init__(BAErrorsConstants.errors.auth.throttled); self.retry_after = retry_after


def _ms(): return int(time.time() * 1000)


def check_password(password):
    """ValueError unless the new password is acceptable (length from setting auth.password_min_len)."""
    n = settings.value(BASettingKeyConstants.AUTH_PASSWORD_MIN_LEN)
    if not isinstance(password, str) or len(password) < n: raise BABadRequestError(BAErrorsConstants.errors.auth.passwordShort, n=n)
    if len(password) > BASecurityLiterals.MAX_PASSWORD_CHARS: raise BABadRequestError(BAErrorsConstants.errors.auth.passwordLong)
    return password


def email(value):
    """None for empty, else a trimmed lowercase address with an @ (no verification: it is only a login name and a contact)."""
    if value is None or not str(value).strip(): return None
    e = v.text(str(value).lower(), BAErrorsConstants.errors.common.what.email, 200)
    local, _, domain = e.partition(BAPatternConstants.AT)
    if not local or BAPatternConstants.DOT not in domain or BAPatternConstants.SPACE in e or domain.startswith(BAPatternConstants.DOT) or domain.endswith(BAPatternConstants.DOT): raise BABadRequestError(BAErrorsConstants.errors.auth.emailInvalid)
    return e


def _throttle(identifier, ip):
    """Raise Throttled when this user name or address failed too often inside the window."""
    n, window = settings.value(BASettingKeyConstants.AUTH_MAX_FAILURES), settings.value(BASettingKeyConstants.AUTH_LOCKOUT_WINDOW_S) * 1000
    now = _ms(); worst = 0
    for col, val in ((BAFieldConstants.IDENTIFIER, identifier), (BAFieldConstants.IP, ip)):
        if not val: continue
        ts = repo.failures(col, val, now - window)
        if len(ts) >= n: worst = max(worst, ts[len(ts) - n] + window - now)          # the failure that, once it ages out, frees one attempt
    if worst > 0:
        log.warning(BALogConstants.log.authentication.throttled, identifier, ip or BAPatternConstants.DASH)   # name and address only, never the password
        raise Throttled(max(1, -(-worst // 1000)))


def login(login_name, password, ip=BAPatternConstants.EMPTY, user_agent=BAPatternConstants.EMPTY):
    """-> (token, user). The same Unauthorized for an unknown user, a wrong password and an inactive account."""
    global _DUMMY
    ident = (login_name or BAPatternConstants.EMPTY).strip().lower()
    if not ident or not isinstance(password, str): raise Unauthorized(BAErrorsConstants.errors.auth.invalidCredentials)
    _throttle(ident, ip)
    row = repo.get_login(ident)
    if _DUMMY is None: _DUMMY = BAPasswordHasher.hash_password(BAEnvironmentConstants.SEED_PASSWORD)
    ok = BAPasswordHasher.verify_password(password[:BASecurityLiterals.MAX_PASSWORD_CHARS], (row or {}).get(BAFieldConstants.PASSWORD_HASH) or _DUMMY)
    if not (row and row[BAFieldConstants.PASSWORD_HASH] and ok and row[BAFieldConstants.IS_ACTIVE]):
        repo.record_attempt(ident, ip, False)
        log.warning(BALogConstants.log.authentication.failed, ident, ip or BAPatternConstants.DASH)      # name and address, never the password
        raise Unauthorized(BAErrorsConstants.errors.auth.invalidCredentials)
    repo.clear_failures(ident); repo.record_attempt(ident, ip, True)
    log.debug(BALogConstants.log.authentication.succeeded, ident, ip or BAPatternConstants.DASH)
    token = BAPasswordHasher.new_token(); now = _ms()
    repo.create_session(row[BAFieldConstants.ID], BAPasswordHasher.token_hash(token), now + int(settings.value(BASettingKeyConstants.AUTH_SESSION_MAX_DAYS) * 86400_000), user_agent, ip)
    repo.touch_login(row[BAFieldConstants.ID])
    _prune(now)
    return token, users_repo.get(row[BAFieldConstants.ID])


def _prune(now):
    repo.prune_sessions(now - int(settings.value(BASettingKeyConstants.AUTH_SESSION_IDLE_H) * 3600_000), now)
    repo.prune_attempts(now - max(settings.value(BASettingKeyConstants.AUTH_LOCKOUT_WINDOW_S) * 1000, 86400_000))


def session_user(token):
    """-> (user, session_id) for a live session, else None. Slides the idle timer (written at most once a minute)."""
    if not token: return None
    s = repo.find_session(BAPasswordHasher.token_hash(token))
    if not s: return None
    now = _ms()
    if s[BAFieldConstants.EXPIRES_AT] < now or s[BAFieldConstants.LAST_SEEN_AT] < now - int(settings.value(BASettingKeyConstants.AUTH_SESSION_IDLE_H) * 3600_000):
        repo.delete_session_id(s[BAFieldConstants.ID]); return None
    u = users_repo.get(s[BAFieldConstants.USER_ID])
    if not u or not u.is_active: repo.delete_session_id(s[BAFieldConstants.ID]); return None
    if now - s[BAFieldConstants.LAST_SEEN_AT] > 60_000: repo.touch_session(s[BAFieldConstants.ID], now)
    return u, s[BAFieldConstants.ID]


def logout(token):
    if not token: return
    s = repo.find_session(BAPasswordHasher.token_hash(token))
    repo.delete_session(BAPasswordHasher.token_hash(token))
    if s: hub.drop_session(s[BAFieldConstants.ID])                          # its open live connection ends with it


def change_password(user, session_id, current, new):
    """The user changes their own password: needs the current one; every other session of theirs ends."""
    if not BAPasswordHasher.verify_password(current if isinstance(current, str) else BAPatternConstants.EMPTY, repo.get_hash(user.id) or _DUMMY or BAPasswordHasher.hash_password(BAFieldConstants.X)):
        raise BABadRequestError(BAErrorsConstants.errors.auth.currentPasswordWrong)
    new = check_password(new)
    if new == current: raise BABadRequestError(BAErrorsConstants.errors.auth.passwordSame)
    repo.set_password(user.id, BAPasswordHasher.hash_password(new), False, keep_session=session_id)
    hub.drop_user(user.id, keep_session=session_id)          # the other sessions ended, so do their live connections
    return {BAFieldConstants.CHANGED: True}
