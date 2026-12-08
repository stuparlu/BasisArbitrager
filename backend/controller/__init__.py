"""HTTP layer: routers only parse the request (dto), call one service function and return its result. Authentication is declared per
router in deps.py (user / admin_writes / admin); auth.router holds the only public route (login)."""
from . import accounts, auth, collector, database, errors, events, exchanges, markets, pairs, reports, settings, system, tokens, triangular, users, watchlist, ws

ROUTERS = [auth.router, collector.router, users.router, exchanges.router, tokens.router, accounts.router, pairs.router, markets.router, watchlist.router, triangular.router, events.router, settings.router, reports.router, database.router, system.router, system.public, ws.router]
