"""users + user_auth (1:1 login data). A user without a user_auth row (loaded by hand) reads as inactive, without password, not admin."""
from ..db import IntegrityError, tx
from ..entity import User
from ._util import need, now

_SQL = """SELECT u.id, u.username, u.created_at, a.email,
                 COALESCE(a.is_admin, 0) AS is_admin, COALESCE(a.is_active, 0) AS is_active, COALESCE(a.must_change_password, 0) AS must_change_password,
                 CASE WHEN a.password_hash IS NULL THEN 0 ELSE 1 END AS has_password, a.last_login_at,
                 (SELECT COUNT(*) FROM accounts x WHERE x.user_id=u.id) AS accounts_count,
                 (SELECT COUNT(*) FROM watchlist w WHERE w.user_id=u.id) AS watchlist_count
          FROM users u LEFT JOIN user_auth a ON a.user_id=u.id"""


def list_all():
    with tx() as c: return [User.from_row(r) for r in c.execute(_SQL + " ORDER BY u.id")]


def get(uid):
    with tx() as c:
        r = c.execute(_SQL + " WHERE u.id=?", (uid,)).fetchone()
        return User.from_row(r) if r else None


def _last_admin_guard(c):
    """Called AFTER a change inside the transaction: raising rolls it back. At least one active administrator must remain."""
    if not c.execute("SELECT 1 FROM user_auth WHERE is_admin=1 AND is_active=1 LIMIT 1").fetchone():
        raise ValueError("there must be at least one active administrator")


def _taken(e, username, email):
    msg = str(e)
    return ValueError(f"e-mail '{email}' is already used" if "email" in msg else f"user '{username}' already exists")


def add(username, email=None, password_hash=None, is_admin=False, must_change=False):
    with tx() as c:
        try:
            i = c.execute("INSERT INTO users(username, created_at) VALUES(?,?)", (username, now())).lastrowid
            c.execute("INSERT INTO user_auth(user_id, email, password_hash, is_admin, must_change_password, password_changed_at) VALUES(?,?,?,?,?,?)",
                      (i, email, password_hash, int(is_admin), int(must_change), now() if password_hash else None))
        except IntegrityError as e: raise _taken(e, username, email)
    return get(i)


def rename(uid, username):
    with tx() as c:
        need(c, "users", uid, "user")
        try: c.execute("UPDATE users SET username=? WHERE id=?", (username, uid))
        except IntegrityError: raise ValueError(f"user '{username}' already exists")


def update(uid, username=None, email=..., is_admin=None, is_active=None):
    """Only the given fields change (email=... means 'leave', None clears it). Refuses to remove the last active administrator."""
    with tx() as c:
        need(c, "users", uid, "user")
        c.execute("INSERT INTO user_auth(user_id) SELECT ? WHERE NOT EXISTS (SELECT 1 FROM user_auth WHERE user_id=?)", (uid, uid))
        try:
            if username is not None: c.execute("UPDATE users SET username=? WHERE id=?", (username, uid))
            if email is not ...: c.execute("UPDATE user_auth SET email=? WHERE user_id=?", (email, uid))
            if is_admin is not None: c.execute("UPDATE user_auth SET is_admin=? WHERE user_id=?", (int(is_admin), uid))
            if is_active is not None: c.execute("UPDATE user_auth SET is_active=? WHERE user_id=?", (int(is_active), uid))
        except IntegrityError as e: raise _taken(e, username, email if email is not ... else None)
        _last_admin_guard(c)
        if is_active is False: c.execute("DELETE FROM sessions WHERE user_id=?", (uid,))


def delete(uid):
    with tx() as c:
        need(c, "users", uid, "user"); c.execute("DELETE FROM users WHERE id=?", (uid,))
        _last_admin_guard(c)
