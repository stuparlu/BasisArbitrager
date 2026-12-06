import time

import requests

from ....repository import settings
from ..common.base import Exchange
from ..common.http import get_json



class Jupiter(Exchange):
    """Jupiter (Solana DEX) through the keyless lite-api: /price/v3, /swap/v1/quote, /tokens/v2/search."""
    name = "jupiter"
    calls_per_fetch = 3              # /price/v3 + a sell quote + a buy quote: the scheduler charges this many requests of the exchange's budget per market

    def __init__(self):
        self._decimals = {}          # mint -> decimals

    def _quote(self, base, inm, outm, amount):
        """None = no route (HTTP 4xx other than 429: retrying will not help). 429/5xx are retried."""
        for i in range(settings.value("jupiter.max_attempts")):
            r = requests.get(f"{base}/swap/v1/quote", params=dict(inputMint=inm, outputMint=outm, amount=amount, slippageBps=settings.value("jupiter.slippage_bps")), timeout=settings.value("http.timeout_s"))
            if r.status_code == 200: return r.json()
            if r.status_code != 429 and r.status_code < 500: return None
            time.sleep(settings.value("jupiter.retry_backoff_s") * (i + 1))
        return None

    def _token_decimals(self, api_base, mint):
        if mint not in self._decimals:
            toks = {t["id"]: t for t in get_json(f"{api_base}/tokens/v2/search", query=mint)}
            if mint not in toks: raise ValueError("Jupiter does not know that token mint")
            self._decimals[mint] = int(toks[mint]["decimals"])
        return self._decimals[mint]

    @staticmethod
    def _need_stable(quote):
        stables = settings.value("jupiter.quote_assets")
        if quote not in stables: raise ValueError(f"jupiter quotes only support {list(stables)}")

    def fetch(self, m):
        self._need_stable(m["quote_symbol"])
        base, bm = m["api_base"], m["market_symbol"]
        qm, qd = settings.value("jupiter.quote_assets")[m["quote_symbol"]]; bd = self._token_decimals(base, bm)
        ref = get_json(f"{base}/price/v3", ids=bm)[bm]["usdPrice"]
        usd = settings.value("jupiter.quote_usd")             # a DEX has no order book: bid/ask come from swap quotes of this size
        qs = self._quote(base, bm, qm, int(usd / ref * 10 ** bd))      # sell base -> quote  = bid
        qb = self._quote(base, qm, bm, int(usd * 10 ** qd))            # buy base with quote = ask
        if not qs or not qb: raise RuntimeError("no swap route")
        bid = (int(qs["outAmount"]) / 10 ** qd) / (int(qs["inAmount"]) / 10 ** bd)
        ask = (int(qb["inAmount"]) / 10 ** qd) / (int(qb["outAmount"]) / 10 ** bd)
        return dict(bid=bid, ask=ask, price=(bid + ask) / 2)                 # no depth: a DEX has no book

    def book(self, m, depth):
        """What each trade size would actually get (swap quotes): the DEX's price-level ladder."""
        self._need_stable(m["quote_symbol"])
        base, bm = m["api_base"], m["market_symbol"]
        qm, qd = settings.value("jupiter.quote_assets")[m["quote_symbol"]]; bd = self._token_decimals(base, bm)
        ref = get_json(f"{base}/price/v3", ids=bm)[bm]["usdPrice"]; levels = []
        for usd in settings.value("jupiter.ladder_usd"):
            qs = self._quote(base, bm, qm, int(usd / ref * 10 ** bd)); time.sleep(settings.value("jupiter.ladder_pause_s"))       # sell base -> quote
            qb = self._quote(base, qm, bm, int(usd * 10 ** qd)); time.sleep(settings.value("jupiter.ladder_pause_s"))             # buy base with quote
            if not qs and not qb: break                                                       # no route at this size, none at larger ones
            lv = dict(usd=usd, sell_px=None, buy_px=None, sell_qty=None, buy_qty=None)
            if qs: lv.update(sell_px=(int(qs["outAmount"]) / 10 ** qd) / (int(qs["inAmount"]) / 10 ** bd), sell_qty=int(qs["inAmount"]) / 10 ** bd)
            if qb: lv.update(buy_px=(int(qb["inAmount"]) / 10 ** qd) / (int(qb["outAmount"]) / 10 ** bd), buy_qty=int(qb["outAmount"]) / 10 ** bd)
            levels.append(lv)
        if not levels: raise RuntimeError("no swap route")
        return dict(kind="quotes", levels=levels)

    def validate(self, ex, market_type, symbol, quote):
        if market_type != "dex": raise ValueError("jupiter only has dex markets")
        stables = settings.value("jupiter.quote_assets")
        if quote not in stables: raise ValueError(f"jupiter pairs must be quoted in {list(stables)}")
        self._token_decimals(ex.api_base, symbol)
        if symbol not in get_json(f"{ex.api_base}/price/v3", ids=symbol): raise ValueError("Jupiter has no price for that mint")
        qmint, qdec = stables[quote]
        if not self._quote(ex.api_base, qmint, symbol, int(settings.value("jupiter.validate_usd") * 10 ** qdec)):          # a price without a swap route is useless
            raise ValueError("Jupiter has a price for that token but no swap route (too illiquid to quote)")
