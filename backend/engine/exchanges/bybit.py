import hashlib, hmac, time

import requests

from ...repository import settings
from .base import Exchange
from .http import get_json


class Bybit(Exchange):
    name = "bybit"

    @staticmethod
    def _category(m): return "spot" if m["market_type"] == "spot" else "linear"

    def fetch(self, m):
        r = get_json(f"{m['api_base']}/v5/market/orderbook", category=self._category(m), symbol=m["market_symbol"], limit=1)["result"]
        if not r["b"] or not r["a"]: raise RuntimeError("empty order book")
        (bp, bq), (ap, aq) = r["b"][0], r["a"][0]
        bp, ap = float(bp), float(ap)
        return dict(bid=bp, ask=ap, price=(bp + ap) / 2, bid_depth=float(bq), ask_depth=float(aq))      # depth in coins at the best level

    def book(self, m, depth):
        r = get_json(f"{m['api_base']}/v5/market/orderbook", category=self._category(m), symbol=m["market_symbol"], limit=min(depth, 200))["result"]
        return dict(kind="orderbook", bids=[[float(p), float(q)] for p, q in r["b"]][:depth], asks=[[float(p), float(q)] for p, q in r["a"]][:depth])

    def validate(self, ex, market_type, symbol, quote):
        if market_type not in ("spot", "perp"): raise ValueError("bybit markets are 'spot' or 'perp'")
        r = get_json(f"{ex.api_base}/v5/market/tickers", category="spot" if market_type == "spot" else "linear", symbol=symbol)
        if r.get("retCode") != 0 or not (r.get("result") or {}).get("list"): raise ValueError(f"Bybit has no {market_type} symbol {symbol}")

    def check_account(self, credentials, is_demo):
        """Signed GET /v5/account/wallet-balance (read-only)."""
        key, secret = credentials.get("api_key"), credentials.get("api_secret")
        if not key or not secret: return False, "needs credentials named api_key and api_secret"
        base = "https://api-demo.bybit.com" if is_demo else "https://api.bybit.com"
        ts, recv, qs = str(int(time.time() * 1000)), "5000", "accountType=UNIFIED"
        sign = hmac.new(secret.encode(), (ts + key + recv + qs).encode(), hashlib.sha256).hexdigest()
        try:
            r = requests.get(f"{base}/v5/account/wallet-balance?{qs}", timeout=settings.value("http.timeout_s"),
                             headers={"X-BAPI-API-KEY": key, "X-BAPI-TIMESTAMP": ts, "X-BAPI-RECV-WINDOW": recv, "X-BAPI-SIGN": sign}).json()
            if r.get("retCode") != 0: return False, f"Bybit error {r.get('retCode')}: {r.get('retMsg')}"[:200]
            return True, f"connected ({'demo' if is_demo else 'live'}), equity {float(r['result']['list'][0]['totalEquity']):,.2f}"
        except Exception as e:
            return False, f"{type(e).__name__}: {str(e)[:200]}"
