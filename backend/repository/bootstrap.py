"""First-start seed: the single user 'admin' and its login. Nothing else is seeded (no exchanges, pairs, watchlist); the init/ folder
(not in version control) or the UI fills the rest. Idempotent; never overwrites an existing password."""
import logging, os

from ..util import security
from ..db import tx
from ._util import now

log = logging.getLogger("uvicorn.error")


def seed_defaults():
    """Creates 'admin' when the users table is empty, gives every user a user_auth row, and makes sure some administrator can log in:
    when no active administrator has a password, the first one gets env ADMIN_PASSWORD, or a random password written ONCE to the log
    (must_change_password=1 either way). Returns the generated password (so a database reset can show it) or None."""
    with tx() as c:
        c.execute("INSERT INTO users(username, created_at) SELECT 'admin', ? WHERE NOT EXISTS (SELECT 1 FROM users)", (now(),))
        c.execute("INSERT INTO user_auth(user_id, is_admin) SELECT id, CASE WHEN username='admin' THEN 1 ELSE 0 END FROM users WHERE id NOT IN (SELECT user_id FROM user_auth)")
        if not c.execute("SELECT 1 FROM user_auth WHERE is_admin=1 AND is_active=1 LIMIT 1").fetchone():             # e.g. a loaded database without auth rows
            c.execute("UPDATE user_auth SET is_admin=1, is_active=1 WHERE user_id=(SELECT MIN(id) FROM users)")
        if c.execute("SELECT 1 FROM user_auth WHERE is_admin=1 AND is_active=1 AND password_hash IS NOT NULL LIMIT 1").fetchone(): return None
        r = c.execute("SELECT a.user_id, u.username FROM user_auth a JOIN users u ON u.id=a.user_id WHERE a.is_admin=1 AND a.is_active=1 ORDER BY a.user_id LIMIT 1").fetchone()
        given = os.environ.get("ADMIN_PASSWORD", "")
        password = given or security.random_password()
        c.execute("UPDATE user_auth SET password_hash=?, must_change_password=1, password_changed_at=? WHERE user_id=?", (security.hash_password(password), now(), r[0]))
    if given: log.warning("BasisArbitrager: password of administrator '%s' set from ADMIN_PASSWORD; it must be changed at the first login", r[1])
    else: log.warning("BasisArbitrager: first start. Administrator '%s' has the one-time password: %s (change it at the first login; it is not shown again)", r[1], password)
    return None if given else password
