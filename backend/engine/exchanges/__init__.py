"""Exchange adapters. To add a venue: subclass BAExchange in its own folder (<name>/BA<Exchange>.py) and list it in ADAPTERS."""
from .common import BAExchange
from .binance import BABinance
from .bybit import BABybit
from .jupiter import BAJupiter
from .raydium import BARaydium
from .kyberswap import BAKyberSwap
from .velora import BAVelora
from .openocean import BAOpenOcean

ADAPTERS: dict[str, BAExchange] = {a.name: a for a in (BAJupiter(), BARaydium(), BAKyberSwap(), BAVelora(), BAOpenOcean(), BABybit(), BABinance())}


def get(name):
    """The adapter for an exchange name, or None when the database has an exchange nobody implemented yet."""
    return ADAPTERS.get(name)
