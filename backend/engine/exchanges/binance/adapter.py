import json

import requests

from ....repository import settings
from ..common.base import BookStream, Exchange
from ..common.http import get_json
from ....strings import T
from ....util.errors import BadRequest, Upstream


class BinanceBook(BookStream):
    """`<symbol>@depth20@100ms`: every 100 ms the whole top 20 (no snapshot/diff bookkeeping), on a url that already names the stream."""
    depth = 20

    def __init__(self, symbol): self.url, self.bids, self.asks, self.ready = f"wss://stream.binance.com:9443/ws/{symbol.lower()}@depth20@100ms", [], [], False

    def feed(self, raw):
        try:
            d = json.loads(raw)
            if not isinstance(d, dict) or "bids" not in d or "asks" not in d: return False
            bids = [[float(p), float(q)] for p, q in d["bids"]]; asks = [[float(p), float(q)] for p, q in d["asks"]]
        except (ValueError, TypeError): return False
        self.bids, self.asks, self.ready = bids, asks, True
        return True

    def top(self, n): return (self.bids[:n], self.asks[:n]) if self.ready else None


class Binance(Exchange):
    """Spot only."""
    name = "binance"
    streamable = True

    @staticmethod
    def _spot_only(market_type):
        if market_type != "spot": raise BadRequest(T.errors.binance.spotOnly)

    def fetch(self, m):
        self._spot_only(m["market_type"])
        r = get_json(f"{m['api_base']}/api/v3/ticker/bookTicker", symbol=m["market_symbol"])
        bp, ap = float(r["bidPrice"]), float(r["askPrice"])
        return dict(bid=bp, ask=ap, price=(bp + ap) / 2, bid_depth=float(r["bidQty"]), ask_depth=float(r["askQty"]))     # sizes in coins at the best level

    batch = True

    def fetch_many(self, markets):
        """One bookTicker call with `symbols=[...]` per base url. If the venue rejects the list (one unknown symbol -> HTTP 400) that group falls back to one call per market."""
        groups, out = {}, {}
        for m in markets:
            try: self._spot_only(m["market_type"])
            except Exception as e: out[m["id"]] = e; continue
            groups.setdefault(m["api_base"], []).append(m)
        for base, ms in groups.items():
            if len(ms) == 1: out.update(super().fetch_many(ms)); continue
            try: rows = {t["symbol"]: t for t in get_json(f"{base}/api/v3/ticker/bookTicker", symbols=json.dumps([m["market_symbol"] for m in ms], separators=(",", ":")))}
            except requests.HTTPError as e:
                if e.response is None or e.response.status_code != 400:
                    for m in ms: out[m["id"]] = e
                else: out.update(super().fetch_many(ms))
                continue
            except Exception as e:
                for m in ms: out[m["id"]] = e
                continue
            for m in ms:
                r = rows.get(m["market_symbol"])
                try:
                    if r is None: raise Upstream(T.errors.books.symbolMissing, venue=self.name, symbol=m["market_symbol"])
                    bp, ap = float(r["bidPrice"]), float(r["askPrice"])
                    out[m["id"]] = dict(bid=bp, ask=ap, price=(bp + ap) / 2, bid_depth=float(r["bidQty"]), ask_depth=float(r["askQty"]))
                except Exception as e: out[m["id"]] = e
        return out

    def book(self, m, depth):
        self._spot_only(m["market_type"])
        limit = next(l for l in (5, 10, 20, 50, 100, 500) if l >= depth)
        r = get_json(f"{m['api_base']}/api/v3/depth", symbol=m["market_symbol"], limit=limit)
        return dict(kind="orderbook", bids=[[float(p), float(q)] for p, q in r["bids"]][:depth], asks=[[float(p), float(q)] for p, q in r["asks"]][:depth])

    # ---- websocket feed: `<symbol>@bookTicker` (best bid/ask on every change) on the raw endpoint, topics added and removed with SUBSCRIBE / UNSUBSCRIBE
    _ids = 0

    def stream_group(self, m): return "spot" if m["market_type"] == "spot" else None

    def stream_url(self, group): return "wss://stream.binance.com:9443/ws"

    def stream_topic(self, m): return f"{m['market_symbol'].lower()}@bookTicker"

    def stream_subscribe(self, topics, subscribe=True):
        n = settings.value("feed.binance.subscribe_batch"); topics = sorted(topics); out = []
        for i in range(0, len(topics), n):
            Binance._ids += 1; out.append(json.dumps({"method": "SUBSCRIBE" if subscribe else "UNSUBSCRIBE", "params": topics[i:i + n], "id": Binance._ids}))
        return out

    def stream_parse(self, raw):
        try: d = json.loads(raw)
        except ValueError: return []
        if not isinstance(d, dict) or "s" not in d or "b" not in d: return []          # subscribe acks are {"result": null, "id": n}
        try: bp, ap = float(d["b"]), float(d["a"]); bq, aq = float(d["B"]), float(d["A"])
        except (KeyError, TypeError, ValueError): return []
        return [(f"{d['s'].lower()}@bookTicker", dict(bid=bp, ask=ap, price=(bp + ap) / 2, bid_depth=bq, ask_depth=aq))]

    def book_stream(self, m): return BinanceBook(m["market_symbol"]) if m["market_type"] == "spot" else None

    def validate(self, ex, market_type, symbol, quote, tokens=None):
        if market_type != "spot": raise BadRequest(T.errors.binance.marketsSpotOnly)
        r = requests.get(f"{ex.api_base}/api/v3/ticker/bookTicker", params=dict(symbol=symbol), timeout=settings.value("http.timeout_s"))
        if r.status_code in (400, 404): raise BadRequest(T.errors.binance.noSymbol, symbol=symbol)
        r.raise_for_status()
