from ..db import tx
from ._util import now

DEFAULT_EXCHANGES = (("jupiter", "dex", "https://lite-api.jup.ag"), ("bybit", "cex", "https://api.bybit.com"))


def seed_defaults():
    """Insert the default user and exchanges when missing (idempotent; never overwrites)."""
    with tx() as c:
        n = now()
        c.execute("INSERT INTO users(id, name, created_at) SELECT 1, 'luka', ? WHERE NOT EXISTS (SELECT 1 FROM users)", (n,))
        for name, kind, base in DEFAULT_EXCHANGES:
            c.execute("INSERT INTO exchanges(name, kind, api_base, created_at) SELECT ?,?,?,? WHERE NOT EXISTS (SELECT 1 FROM exchanges WHERE name=?)", (name, kind, base, n, name))
