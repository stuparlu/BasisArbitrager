"""Login data: password hashes, sessions and login attempts. `get_login` is the only place a password hash leaves the database."""
from ..database import tx
from .BARepositoryUtil import need, now
from ..common.constants.BADatabaseConstants import BADatabaseConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.constants.BASqlConstants import BASqlConstants


def get_login(login):
    """Row {id, username, password_hash, is_active} for a username or e-mail (case-insensitive, e-mail is stored lowercased), or None."""
    with tx() as c:
        r = c.execute(BASqlConstants.AUTH_SELECT_LOGIN, (login, login, login)).fetchone()
        return dict(r) if r else None


def get_hash(uid):
    with tx() as c:
        r = c.execute(BASqlConstants.SELECT_USER_AUTH_BY_USER_2, (uid,)).fetchone()
        return r[0] if r else None


def set_password(uid, password_hash, must_change, keep_session=None):
    """Store a new hash and end every session of that user except `keep_session` (a session id)."""
    with tx() as c:
        need(c, BADatabaseConstants.TABLE_USERS, uid)
        c.execute(BASqlConstants.INSERT_USER_AUTH_BY_USER_EXISTS, (uid, uid))
        c.execute(BASqlConstants.UPDATE_USER_AUTH_BY_USER_8, (password_hash, int(must_change), now(), uid))
        if keep_session is None: c.execute(BASqlConstants.DELETE_SESSIONS_BY_USER, (uid,))
        else: c.execute(BASqlConstants.DELETE_SESSIONS_BY_USER_2, (uid, keep_session))


def clear_must_change(uid):
    with tx() as c: c.execute(BASqlConstants.UPDATE_USER_AUTH_BY_USER_6, (uid,))


def touch_login(uid):
    with tx() as c: c.execute(BASqlConstants.UPDATE_USER_AUTH_BY_USER_5, (now(), uid))


# ---- sessions
def create_session(uid, token_hash, expires_at, user_agent, ip):
    t = now()
    with tx() as c:
        return c.execute(BASqlConstants.INSERT_SESSIONS,
                         (uid, token_hash, t, t, expires_at, (user_agent or BAPatternConstants.EMPTY)[:300], ip)).lastrowid


def find_session(token_hash):
    """{id, user_id, created_at, last_seen_at, expires_at} or None."""
    with tx() as c:
        r = c.execute(BASqlConstants.SELECT_SESSIONS_BY_TOKEN, (token_hash,)).fetchone()
        return dict(r) if r else None


def touch_session(sid, ts):
    with tx() as c: c.execute(BASqlConstants.UPDATE_SESSIONS_BY_ID, (ts, sid))


def delete_session(token_hash):
    with tx() as c: c.execute(BASqlConstants.DELETE_SESSIONS_BY_TOKEN, (token_hash,))


def delete_session_id(sid):
    with tx() as c: c.execute(BASqlConstants.DELETE_SESSIONS_BY_ID, (sid,))


def prune_sessions(idle_before, now_ms):
    """Drop sessions past their absolute end or idle for too long."""
    with tx() as c: c.execute(BASqlConstants.DELETE_SESSIONS_UNSEEN, (now_ms, idle_before))


# ---- login attempts (throttling)
def record_attempt(identifier, ip, ok):
    with tx() as c: c.execute(BASqlConstants.INSERT_LOGIN_ATTEMPTS, (identifier[:200], ip[:100], now(), int(ok)))


def clear_failures(identifier):
    with tx() as c: c.execute(BASqlConstants.DELETE_LOGIN_ATTEMPTS_FILTERED, (identifier[:200],))


def failures(column, value, since):
    """Timestamps (ms, ascending) of failed attempts by identifier or ip since `since`."""
    assert column in (BAFieldConstants.IDENTIFIER, BAFieldConstants.IP)
    with tx() as c: return [r[0] for r in c.execute(f"{BASqlConstants.SELECT_LOGIN_ATTEMPTS}{column}{BASqlConstants.SQL_FRAGMENT_6}", (value, since))]


def prune_attempts(before):
    with tx() as c: c.execute(BASqlConstants.DELETE_LOGIN_ATTEMPTS_FILTERED_2, (before,))
