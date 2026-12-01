"""Login data: password hashes, sessions and login attempts. `get_login` is the only place a password hash leaves the database."""
from ..db import tx
from ._util import need, now


def get_login(login):
    """Row {id, username, password_hash, is_active} for a username or e-mail (case-insensitive, e-mail is stored lowercased), or None."""
    with tx() as c:
        r = c.execute("""SELECT u.id, u.username, a.password_hash, a.is_active FROM users u JOIN user_auth a ON a.user_id=u.id
                         WHERE lower(u.username)=? OR a.email=? ORDER BY CASE WHEN lower(u.username)=? THEN 0 ELSE 1 END, u.id LIMIT 1""", (login, login, login)).fetchone()
        return dict(r) if r else None


def get_hash(uid):
    with tx() as c:
        r = c.execute("SELECT password_hash FROM user_auth WHERE user_id=?", (uid,)).fetchone()
        return r[0] if r else None


def set_password(uid, password_hash, must_change, keep_session=None):
    """Store a new hash and end every session of that user except `keep_session` (a session id)."""
    with tx() as c:
        need(c, "users", uid, "user")
        c.execute("INSERT INTO user_auth(user_id) SELECT ? WHERE NOT EXISTS (SELECT 1 FROM user_auth WHERE user_id=?)", (uid, uid))
        c.execute("UPDATE user_auth SET password_hash=?, must_change_password=?, password_changed_at=? WHERE user_id=?", (password_hash, int(must_change), now(), uid))
        if keep_session is None: c.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
        else: c.execute("DELETE FROM sessions WHERE user_id=? AND id<>?", (uid, keep_session))


def clear_must_change(uid):
    with tx() as c: c.execute("UPDATE user_auth SET must_change_password=0 WHERE user_id=?", (uid,))


def touch_login(uid):
    with tx() as c: c.execute("UPDATE user_auth SET last_login_at=? WHERE user_id=?", (now(), uid))


# ---- sessions
def create_session(uid, token_hash, expires_at, user_agent, ip):
    t = now()
    with tx() as c:
        return c.execute("INSERT INTO sessions(user_id, token_hash, created_at, last_seen_at, expires_at, user_agent, ip) VALUES(?,?,?,?,?,?,?)",
                         (uid, token_hash, t, t, expires_at, (user_agent or "")[:300], ip)).lastrowid


def find_session(token_hash):
    """{id, user_id, created_at, last_seen_at, expires_at} or None."""
    with tx() as c:
        r = c.execute("SELECT id, user_id, created_at, last_seen_at, expires_at FROM sessions WHERE token_hash=?", (token_hash,)).fetchone()
        return dict(r) if r else None


def touch_session(sid, ts):
    with tx() as c: c.execute("UPDATE sessions SET last_seen_at=? WHERE id=?", (ts, sid))


def delete_session(token_hash):
    with tx() as c: c.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash,))


def delete_session_id(sid):
    with tx() as c: c.execute("DELETE FROM sessions WHERE id=?", (sid,))


def prune_sessions(idle_before, now_ms):
    """Drop sessions past their absolute end or idle for too long."""
    with tx() as c: c.execute("DELETE FROM sessions WHERE expires_at<? OR last_seen_at<?", (now_ms, idle_before))


# ---- login attempts (throttling)
def record_attempt(identifier, ip, ok):
    with tx() as c: c.execute("INSERT INTO login_attempts(identifier, ip, ts, ok) VALUES(?,?,?,?)", (identifier[:200], ip[:100], now(), int(ok)))


def clear_failures(identifier):
    with tx() as c: c.execute("DELETE FROM login_attempts WHERE identifier=? AND ok=0", (identifier[:200],))


def failures(column, value, since):
    """Timestamps (ms, ascending) of failed attempts by identifier or ip since `since`."""
    assert column in ("identifier", "ip")
    with tx() as c: return [r[0] for r in c.execute(f"SELECT ts FROM login_attempts WHERE {column}=? AND ok=0 AND ts>=? ORDER BY ts", (value, since))]


def prune_attempts(before):
    with tx() as c: c.execute("DELETE FROM login_attempts WHERE ts<?", (before,))
