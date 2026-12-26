"""Exchange adapters, split by venue kind: cex/<name>/ and dex/<name>/, one folder per venue, each holding BA<Exchange>.py.
To add a venue: subclass BAExchange (or BADexExchange) in its own folder and list it in ADAPTERS."""
from .common import BAExchange
from .cex.binance import BABinance
from .cex.bybit import BABybit
from .cex.lbank import BALbank
from .cex.mexc import BAMexc
from .dex.jupiter import BAJupiter

ADAPTERS: dict[str, BAExchange] = {a.name: a for a in (BAJupiter(), BABybit(), BABinance(), BAMexc(), BALbank())}


def get(name):
    """The adapter for an exchange name, or None when the database has an exchange nobody implemented yet."""
    return ADAPTERS.get(name)
