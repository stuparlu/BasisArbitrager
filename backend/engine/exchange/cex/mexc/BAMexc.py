import hashlib, hmac, time

from ...common.cex.BACexExchange import BACexExchange
from ...common.BARestEngine import BARestEngine
from .....common.constants.BAAccountCheckConstants import BAAccountCheckConstants
from .....common.constants.BAErrorsConstants import BAErrorsConstants
from .....common.dependencies.errors import BABadRequestError, BAUpstreamError
from .....common.constants.BARouteConstants import BARouteConstants
from .....common.constants.BAFieldConstants import BAFieldConstants
from .....common.constants.BAHttpConstants import BAHttpConstants
from .....common.constants.BAPatternConstants import BAPatternConstants
from .....common.constants.BAVocabularyConstants import BAVocabularyConstants


class BAMexc(BACexExchange):
    """Spot only (MEXC Spot V3, https://api.mexc.com). One no-symbol bookTicker call prices a whole group;
    the rest is the Binance shape. `check_account` is a signed GET /api/v3/account."""
    name = BAVocabularyConstants.MEXC

    @staticmethod
    def _spot_only(market_type):
        """errors.mexc.spotOnly unless market_type == 'spot' (fetch, book)."""
        if market_type != BAVocabularyConstants.SPOT: raise BABadRequestError(BAErrorsConstants.errors.mexc.spotOnly)

    @staticmethod
    def _quote(row):
        """bookTicker row -> {bid, ask, price, bid_depth, ask_depth}; a missing/empty side raises errors.books.emptyBook."""
        try:
            bp, ap = float(row[BAFieldConstants.BID_PRICE]), float(row[BAFieldConstants.ASK_PRICE])
            return dict(bid=bp, ask=ap, price=(bp + ap) / 2, bid_depth=float(row[BAFieldConstants.BID_QTY]), ask_depth=float(row[BAFieldConstants.ASK_QTY]))
        except (KeyError, TypeError, ValueError):
            raise BAUpstreamError(BAErrorsConstants.errors.books.emptyBook, venue=BAVocabularyConstants.MEXC)

    def fetch(self, m):
        self._spot_only(m[BAFieldConstants.MARKET_TYPE])
        return self._quote(BARestEngine.get_json(m[BAFieldConstants.API_BASE] + BARouteConstants.External.Mexc.TICKER, symbol=m[BAFieldConstants.MARKET_SYMBOL]))

    def fetch_many(self, markets):
        """One no-parameter bookTicker call per api_base group answers every symbol (the venue ignores a symbol list); a group of one uses the plain fetch."""
        groups, out = {}, {}
        for m in markets:
            try: self._spot_only(m[BAFieldConstants.MARKET_TYPE])
            except Exception as e: out[m[BAFieldConstants.ID]] = e; continue
            groups.setdefault(m[BAFieldConstants.API_BASE], []).append(m)
        for base, ms in groups.items():
            if len(ms) == 1: out.update(super().fetch_many(ms)); continue
            try: rows = {t[BAFieldConstants.SYMBOL]: t for t in BARestEngine.get_json(base + BARouteConstants.External.Mexc.TICKER)}
            except Exception as e:
                for m in ms: out[m[BAFieldConstants.ID]] = e
                continue
            for m in ms:
                row = rows.get(m[BAFieldConstants.MARKET_SYMBOL])
                try:
                    if row is None: raise BAUpstreamError(BAErrorsConstants.errors.books.symbolMissing, venue=self.name, symbol=m[BAFieldConstants.MARKET_SYMBOL])
                    out[m[BAFieldConstants.ID]] = self._quote(row)
                except Exception as e: out[m[BAFieldConstants.ID]] = e
        return out

    def book(self, m, depth):
        self._spot_only(m[BAFieldConstants.MARKET_TYPE])
        r = BARestEngine.get_json(m[BAFieldConstants.API_BASE] + BARouteConstants.External.Mexc.DEPTH, symbol=m[BAFieldConstants.MARKET_SYMBOL], limit=min(depth, 5000))
        return self._book(r[BAFieldConstants.BIDS], r[BAFieldConstants.ASKS], depth)

    def validate(self, ex, market_type, symbol, quote, tokens=None):
        """market_type != 'spot' -> errors.mexc.marketsSpotOnly. MEXC answers HTTP 200 with an empty `symbols` array for an unknown symbol."""
        if market_type != BAVocabularyConstants.SPOT: raise BABadRequestError(BAErrorsConstants.errors.mexc.marketsSpotOnly)
        r = BARestEngine.get_json(ex.api_base + BARouteConstants.External.Mexc.EXCHANGE_INFO, symbol=symbol)
        if not r.get(BAFieldConstants.SYMBOLS): raise BABadRequestError(BAErrorsConstants.errors.mexc.noSymbol, symbol=symbol)

    def check_account(self, credentials, is_demo):
        """Signed GET /api/v3/account, read-only. MEXC documents no demo host: always live, `is_demo` is ignored."""
        key, secret = credentials.get(BAFieldConstants.API_KEY), credentials.get(BAFieldConstants.API_SECRET)
        if not key or not secret: return False, BAAccountCheckConstants.accountCheck.needsCredentials
        ts, recv = str(int(time.time() * 1000)), BAPatternConstants.FIVE_THOUSAND
        qs = BAHttpConstants.QUERY_MEXC_ACCOUNT.format(timestamp=ts, recv_window=recv)
        sign = hmac.new(secret.encode(), qs.encode(), hashlib.sha256).hexdigest()
        try:
            r = BARestEngine.request(BAFieldConstants.HTTPS_API_MEXC_COM + BARouteConstants.External.Mexc.ACCOUNT + qs + BAHttpConstants.QUERY_MEXC_SIGNATURE.format(signature=sign),
                                     headers={BAHttpConstants.HEADER_MEXC_API_KEY: key}).json()
            balances = r.get(BAFieldConstants.BALANCES)
            if balances is None: return False, BAAccountCheckConstants.accountCheck.mexcError.fill(code=r.get(BAFieldConstants.CODE), message=r.get(BAFieldConstants.MSG))[:200]
            usdt = next((b for b in balances if b.get(BAFieldConstants.ASSET) == BAVocabularyConstants.USDT), None)
            return True, BAAccountCheckConstants.accountCheck.connectedBalance.fill(mode=BAAccountCheckConstants.accountCheck.mode.live,
                                                                                  balance=f"{float(usdt[BAFieldConstants.FREE]) if usdt else 0.0:,.2f}")
        except Exception as e:
            return False, f"{type(e).__name__}{BAPatternConstants.COLON_SPACE}{str(e)[:200]}"
