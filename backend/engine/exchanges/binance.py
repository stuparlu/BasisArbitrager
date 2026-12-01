import requests

from ...repository import settings
from .base import Exchange
from .http import get_json


class Binance(Exchange):
    """Spot only."""
    name = "binance"

    @staticmethod
    def _spot_only(market_type):
        if market_type != "spot": raise ValueError("binance supports spot markets only")

    def fetch(self, m):
        self._spot_only(m["market_type"])
        r = get_json(f"{m['api_base']}/api/v3/ticker/bookTicker", symbol=m["market_symbol"])
        bp, ap = float(r["bidPrice"]), float(r["askPrice"])
        return dict(bid=bp, ask=ap, price=(bp + ap) / 2, bid_depth=float(r["bidQty"]), ask_depth=float(r["askQty"]))     # sizes in coins at the best level

    def book(self, m, depth):
        self._spot_only(m["market_type"])
        limit = next(l for l in (5, 10, 20, 50, 100, 500) if l >= depth)
        r = get_json(f"{m['api_base']}/api/v3/depth", symbol=m["market_symbol"], limit=limit)
        return dict(kind="orderbook", bids=[[float(p), float(q)] for p, q in r["bids"]][:depth], asks=[[float(p), float(q)] for p, q in r["asks"]][:depth])

    def validate(self, ex, market_type, symbol, quote):
        if market_type != "spot": raise ValueError("binance markets are 'spot' only")
        r = requests.get(f"{ex.api_base}/api/v3/ticker/bookTicker", params=dict(symbol=symbol), timeout=settings.value("http.timeout_s"))
        if r.status_code in (400, 404): raise ValueError(f"Binance has no spot symbol {symbol}")
        r.raise_for_status()
