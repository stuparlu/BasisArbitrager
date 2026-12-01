from ..db import IntegrityError, tx
from ..entity import User
from ._util import need, now

_SQL = """SELECT u.*, (SELECT COUNT(*) FROM accounts a WHERE a.user_id=u.id) AS accounts_count,
                      (SELECT COUNT(*) FROM watchlist w WHERE w.user_id=u.id) AS watchlist_count FROM users u"""


def list_all():
    with tx() as c: return [User.from_row(r) for r in c.execute(_SQL + " ORDER BY u.id")]


def get(uid):
    with tx() as c:
        r = c.execute(_SQL + " WHERE u.id=?", (uid,)).fetchone()
        return User.from_row(r) if r else None


def add(username):
    with tx() as c:
        try: i = c.execute("INSERT INTO users(username, created_at) VALUES(?,?)", (username, now())).lastrowid
        except IntegrityError: raise ValueError(f"user '{username}' already exists")
    return get(i)


def rename(uid, username):
    with tx() as c:
        need(c, "users", uid, "user")
        try: c.execute("UPDATE users SET username=? WHERE id=?", (username, uid))
        except IntegrityError: raise ValueError(f"user '{username}' already exists")


def delete(uid):
    with tx() as c: need(c, "users", uid, "user"); c.execute("DELETE FROM users WHERE id=?", (uid,))
