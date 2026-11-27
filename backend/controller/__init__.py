"""HTTP layer: routers only parse the request (dto), call one service function and return its result."""
from . import accounts, collector, exchanges, markets, pairs, users, watchlist

ROUTERS = [collector.router, users.router, exchanges.router, accounts.router, pairs.router, markets.router, watchlist.router]
