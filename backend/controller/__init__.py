"""HTTP layer: routers only parse the request (dto), call one service function and return its result."""
from . import accounts, collector, database, exchanges, markets, pairs, reports, settings, system, users, watchlist

ROUTERS = [collector.router, users.router, exchanges.router, accounts.router, pairs.router, markets.router, watchlist.router, settings.router, reports.router, database.router, system.router]
