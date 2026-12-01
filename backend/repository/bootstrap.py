from ..db import tx
from ._util import now


def seed_defaults():
    """First start only: an empty users table gets one user, 'admin'. Nothing else is seeded (no exchanges, pairs, watchlist);
    the init/ folder (not in version control) or the UI fills the rest. Idempotent; never overwrites."""
    with tx() as c:
        c.execute("INSERT INTO users(username, created_at) SELECT 'admin', ? WHERE NOT EXISTS (SELECT 1 FROM users)", (now(),))
