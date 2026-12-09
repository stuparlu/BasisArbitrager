"""The base of a centralised venue: markets named by a symbol, quotes over REST, an order book over REST."""
from .....common.constants.BAFieldConstants import BAFieldConstants
from ..BAExchange import BAExchange


class BACexExchange(BAExchange):
    """A CEX adapter subclasses this and supplies `fetch` (plus `fetch_many` when the venue prices a whole group with one call), `book` and `validate`.
    A CEX market is named by its venue symbol, never by a token pair, and its depth is a real order book (a DEX has neither)."""

    batch = True                                                                   # every CEX here answers a whole group of markets with one request

    def _book(self, bids, asks, depth):
        """{kind: orderbook, bids, asks} from the raw [price, qty] rows of a REST depth reply (strings or numbers), cut to `depth`."""
        return dict(kind=BAFieldConstants.ORDERBOOK, bids=[[float(p), float(q)] for p, q in bids][:depth], asks=[[float(p), float(q)] for p, q in asks][:depth])
