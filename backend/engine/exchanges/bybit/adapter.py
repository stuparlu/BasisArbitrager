import hashlib, hmac, json, time

import requests

from ....repository import settings
from ..common.base import BookGap, BookStream, Exchange
from ..common.http import get_json
from ....strings import T
from ....util.errors import BadRequest, Upstream


class BybitBook(BookStream):
    """`orderbook.50.<SYMBOL>`: a snapshot, then deltas (size 0 removes a level). `u` counts the pushes: a gap breaks the book, `u == 1` is a snapshot after a venue restart."""
    depth = 50

    def __init__(self, category, symbol):
        self.topic, self.url = f"orderbook.50.{symbol}", f"wss://stream.bybit.com/v5/public/{category}"
        self.bids, self.asks, self.u, self.ready = {}, {}, None, False

    def subscribe(self): return [json.dumps({"op": "subscribe", "args": [self.topic]})]

    def ping(self): return json.dumps({"op": "ping"})

    def feed(self, raw):
        try: msg = json.loads(raw)
        except ValueError: return False
        if not isinstance(msg, dict) or msg.get("topic") != self.topic: return False
        d = msg.get("data") or {}
        try:
            u = int(d["u"]); b = [(float(p), float(q)) for p, q in d.get("b") or []]; a = [(float(p), float(q)) for p, q in d.get("a") or []]
        except (KeyError, TypeError, ValueError): return False
        if msg.get("type") == "snapshot" or u == 1: self.bids, self.asks, self.ready = {}, {}, True
        elif not self.ready: return False                                  # a delta before the first snapshot
        elif u != self.u + 1: raise BookGap(f"update id {u} after {self.u}")
        for side, levels in ((self.bids, b), (self.asks, a)):
            for p, q in levels:
                if q == 0: side.pop(p, None)
                else: side[p] = q
        self.u = u
        return True

    def top(self, n):
        if not self.ready: return None
        return ([[p, self.bids[p]] for p in sorted(self.bids, reverse=True)[:n]], [[p, self.asks[p]] for p in sorted(self.asks)[:n]])


class Bybit(Exchange):
    name = "bybit"
    streamable = True

    @staticmethod
    def _category(m): return "spot" if m["market_type"] == "spot" else "linear"

    def fetch(self, m):
        r = get_json(f"{m['api_base']}/v5/market/orderbook", category=self._category(m), symbol=m["market_symbol"], limit=1)["result"]
        if not r["b"] or not r["a"]: raise Upstream(T.errors.books.emptyBook, venue=self.name)
        (bp, bq), (ap, aq) = r["b"][0], r["a"][0]
        bp, ap = float(bp), float(ap)
        return dict(bid=bp, ask=ap, price=(bp + ap) / 2, bid_depth=float(bq), ask_depth=float(aq))      # depth in coins at the best level

    batch = True

    def fetch_many(self, markets):
        """One /v5/market/tickers call per (base url, category) answers every market of that group; a group of one uses the plain fetch."""
        groups, out = {}, {}
        for m in markets: groups.setdefault((m["api_base"], self._category(m)), []).append(m)
        for (base, cat), ms in groups.items():
            if len(ms) == 1: out.update(super().fetch_many(ms)); continue
            try: rows = {t["symbol"]: t for t in get_json(f"{base}/v5/market/tickers", category=cat)["result"]["list"]}
            except Exception as e:
                for m in ms: out[m["id"]] = e
                continue
            for m in ms:
                t = rows.get(m["market_symbol"])
                try:
                    if t is None: raise Upstream(T.errors.books.symbolMissing, venue=self.name, symbol=m["market_symbol"])
                    if not t.get("bid1Price") or not t.get("ask1Price"): raise Upstream(T.errors.books.emptyBook, venue=self.name)
                    bp, ap = float(t["bid1Price"]), float(t["ask1Price"])
                    out[m["id"]] = dict(bid=bp, ask=ap, price=(bp + ap) / 2, bid_depth=float(t["bid1Size"]), ask_depth=float(t["ask1Size"]))
                except Exception as e: out[m["id"]] = e
        return out

    def book(self, m, depth):
        r = get_json(f"{m['api_base']}/v5/market/orderbook", category=self._category(m), symbol=m["market_symbol"], limit=min(depth, 200))["result"]
        return dict(kind="orderbook", bids=[[float(p), float(q)] for p, q in r["b"]][:depth], asks=[[float(p), float(q)] for p, q in r["a"]][:depth])

    # ---- websocket feed: public v5 `orderbook.1.<SYMBOL>` (each push is the full best bid/ask), one connection per category (spot, linear)
    def stream_group(self, m): return self._category(m)

    def stream_url(self, group): return f"wss://stream.bybit.com/v5/public/{group}"

    def stream_topic(self, m): return f"orderbook.1.{m['market_symbol']}"

    def stream_subscribe(self, topics, subscribe=True):
        n = settings.value("feed.bybit.subscribe_batch"); topics = sorted(topics)
        return [json.dumps({"op": "subscribe" if subscribe else "unsubscribe", "args": topics[i:i + n]}) for i in range(0, len(topics), n)]

    def stream_ping(self): return json.dumps({"op": "ping"})

    def stream_parse(self, raw):
        try: msg = json.loads(raw)
        except ValueError: return []
        if not isinstance(msg, dict) or not str(msg.get("topic", "")).startswith("orderbook.1."): return []
        d = msg.get("data") or {}
        try:
            (bp, bq), (ap, aq) = d["b"][0], d["a"][0]                # a push that lacks one side (a delta) is not a complete quote: skip it
            bp, ap = float(bp), float(ap)
        except (KeyError, IndexError, TypeError, ValueError): return []
        return [(msg["topic"], dict(bid=bp, ask=ap, price=(bp + ap) / 2, bid_depth=float(bq), ask_depth=float(aq)))]

    def book_stream(self, m): return BybitBook(self._category(m), m["market_symbol"])

    def validate(self, ex, market_type, symbol, quote, tokens=None):
        if market_type not in ("spot", "perp"): raise BadRequest(T.errors.bybit.marketTypes)
        r = get_json(f"{ex.api_base}/v5/market/tickers", category="spot" if market_type == "spot" else "linear", symbol=symbol)
        if r.get("retCode") != 0 or not (r.get("result") or {}).get("list"): raise BadRequest(T.errors.bybit.noSymbol, market_type=market_type, symbol=symbol)

    def check_account(self, credentials, is_demo):
        """Signed GET /v5/account/wallet-balance (read-only)."""
        key, secret = credentials.get("api_key"), credentials.get("api_secret")
        if not key or not secret: return False, T.accountCheck.needsCredentials
        base = "https://api-demo.bybit.com" if is_demo else "https://api.bybit.com"
        ts, recv, qs = str(int(time.time() * 1000)), "5000", "accountType=UNIFIED"
        sign = hmac.new(secret.encode(), (ts + key + recv + qs).encode(), hashlib.sha256).hexdigest()
        try:
            r = requests.get(f"{base}/v5/account/wallet-balance?{qs}", timeout=settings.value("http.timeout_s"),
                             headers={"X-BAPI-API-KEY": key, "X-BAPI-TIMESTAMP": ts, "X-BAPI-RECV-WINDOW": recv, "X-BAPI-SIGN": sign}).json()
            if r.get("retCode") != 0: return False, T.accountCheck.bybitError.fill(code=r.get('retCode'), message=r.get('retMsg'))[:200]
            return True, T.accountCheck.connected.fill(mode=T.accountCheck.mode.demo if is_demo else T.accountCheck.mode.live, equity=f"{float(r['result']['list'][0]['totalEquity']):,.2f}")
        except Exception as e:
            return False, f"{type(e).__name__}: {str(e)[:200]}"
