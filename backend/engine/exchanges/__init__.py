"""Exchange adapters. To add a venue: write a subclass of Exchange in its own folder (<name>/adapter.py) and list it in ADAPTERS."""
from .common import Exchange
from .binance import Binance
from .bybit import Bybit
from .jupiter import Jupiter

ADAPTERS: dict[str, Exchange] = {a.name: a for a in (Jupiter(), Bybit(), Binance())}


def get(name):
    """The adapter for an exchange name, or None when the database has an exchange nobody implemented yet."""
    return ADAPTERS.get(name)
