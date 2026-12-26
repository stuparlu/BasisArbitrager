import hashlib, hmac, secrets, time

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


class BALbank(BACexExchange):
    """Spot only (LBank V3, https://openapi.lbank.com). Market data is POST + JSON; every call carries the
    ex-timestamp header (Unix ns). `check_account` is a signed GET of the spot wallet balance."""
    name = BAVocabularyConstants.LBANK

    @staticmethod
    def _spot_only(market_type):
        """errors.lbank.spotOnly unless market_type == 'spot' (fetch, book)."""
        if market_type != BAVocabularyConstants.SPOT: raise BABadRequestError(BAErrorsConstants.errors.lbank.spotOnly)

    @staticmethod
    def _public_headers():
        """{ex-timestamp: Unix nanoseconds} — built per call, never cached."""
        return {BAHttpConstants.HEADER_LBANK_TIMESTAMP: str(time.time_ns())}

    def _ask(self, url, body):
        """POST a public JSON body; a business code other than 200 raises errors.exchange.upstream. Returns the whole reply (callers read `data`)."""
        reply = BARestEngine.post_json(url, body=body, headers=self._public_headers())
        if int(reply.get(BAFieldConstants.CODE) or 0) != 200:
            raise BAUpstreamError(BAErrorsConstants.errors.exchange.upstream, venue=self.name, code=reply.get(BAFieldConstants.CODE), message=reply.get(BAFieldConstants.MESSAGE))
        return reply

    @staticmethod
    def _quote(row):
        """A tickers row (camelCase: bid1Price, bid1Size, ask1Price, ask1Size) -> {bid, ask, price, bid_depth, ask_depth}; a missing/empty side raises errors.books.emptyBook."""
        try:
            bp, ap = float(row[BAFieldConstants.BID1_PRICE]), float(row[BAFieldConstants.ASK1_PRICE])
            return dict(bid=bp, ask=ap, price=(bp + ap) / 2, bid_depth=float(row[BAFieldConstants.BID1_SIZE]), ask_depth=float(row[BAFieldConstants.ASK1_SIZE]))
        except (KeyError, TypeError, ValueError):
            raise BAUpstreamError(BAErrorsConstants.errors.books.emptyBook, venue=BAVocabularyConstants.LBANK)

    def fetch(self, m):
        self._spot_only(m[BAFieldConstants.MARKET_TYPE])
        reply = self._ask(m[BAFieldConstants.API_BASE] + BARouteConstants.External.Lbank.TICKERS,
                          {BAFieldConstants.CATEGORY: BAVocabularyConstants.SPOT, BAFieldConstants.SYMBOLS: [m[BAFieldConstants.MARKET_SYMBOL]]})
        rows = (reply.get(BAFieldConstants.DATA) or {}).get(BAFieldConstants.LIST) or []
        row = next((t for t in rows if t.get(BAFieldConstants.SYMBOL) == m[BAFieldConstants.MARKET_SYMBOL]), None)
        if row is None: raise BAUpstreamError(BAErrorsConstants.errors.books.symbolMissing, venue=self.name, symbol=m[BAFieldConstants.MARKET_SYMBOL])
        return self._quote(row)

    def fetch_many(self, markets):
        """One tickers POST per 100 watched symbols of an api_base group; the same row shape as `fetch`, so one parser serves both."""
        groups, out = {}, {}
        for m in markets:
            try: self._spot_only(m[BAFieldConstants.MARKET_TYPE])
            except Exception as e: out[m[BAFieldConstants.ID]] = e; continue
            groups.setdefault(m[BAFieldConstants.API_BASE], []).append(m)
        for base, ms in groups.items():
            for start in range(0, len(ms), 100):
                chunk = ms[start:start + 100]
                try:
                    reply = self._ask(base + BARouteConstants.External.Lbank.TICKERS,
                                      {BAFieldConstants.CATEGORY: BAVocabularyConstants.SPOT, BAFieldConstants.SYMBOLS: [m[BAFieldConstants.MARKET_SYMBOL] for m in chunk]})
                    rows = {t.get(BAFieldConstants.SYMBOL): t for t in ((reply.get(BAFieldConstants.DATA) or {}).get(BAFieldConstants.LIST) or [])}
                except Exception as e:
                    for m in chunk: out[m[BAFieldConstants.ID]] = e
                    continue
                for m in chunk:
                    row = rows.get(m[BAFieldConstants.MARKET_SYMBOL])
                    try:
                        if row is None: raise BAUpstreamError(BAErrorsConstants.errors.books.symbolMissing, venue=self.name, symbol=m[BAFieldConstants.MARKET_SYMBOL])
                        out[m[BAFieldConstants.ID]] = self._quote(row)
                    except Exception as e: out[m[BAFieldConstants.ID]] = e
        return out

    def book(self, m, depth):
        self._spot_only(m[BAFieldConstants.MARKET_TYPE])
        reply = self._ask(m[BAFieldConstants.API_BASE] + BARouteConstants.External.Lbank.DEPTH,
                          {BAFieldConstants.CATEGORY: BAVocabularyConstants.SPOT, BAFieldConstants.SYMBOL: m[BAFieldConstants.MARKET_SYMBOL], BAFieldConstants.DEPTH: min(depth, 200)})
        data = reply.get(BAFieldConstants.DATA) or {}
        bids = [(r[BAFieldConstants.PRICE], r[BAFieldConstants.QUANTITY]) for r in (data.get(BAFieldConstants.BIDS) or [])]
        asks = [(r[BAFieldConstants.PRICE], r[BAFieldConstants.QUANTITY]) for r in (data.get(BAFieldConstants.ASKS) or [])]
        return self._book(bids, asks, depth)

    def validate(self, ex, market_type, symbol, quote, tokens=None):
        """market_type != 'spot' -> errors.lbank.marketsSpotOnly. An empty `data.list` is errors.lbank.noSymbol."""
        if market_type != BAVocabularyConstants.SPOT: raise BABadRequestError(BAErrorsConstants.errors.lbank.marketsSpotOnly)
        reply = self._ask(ex.api_base + BARouteConstants.External.Lbank.SYMBOLS, {BAFieldConstants.CATEGORY: BAVocabularyConstants.SPOT, BAFieldConstants.SYMBOL: symbol})
        if not (reply.get(BAFieldConstants.DATA) or {}).get(BAFieldConstants.LIST): raise BABadRequestError(BAErrorsConstants.errors.lbank.noSymbol, symbol=symbol)

    def check_account(self, credentials, is_demo):
        """Signed GET /api/v3/account/wallet-balance?category=spot, read-only. No demo host is documented: always live, `is_demo` is ignored."""
        key, secret = credentials.get(BAFieldConstants.API_KEY), credentials.get(BAFieldConstants.API_SECRET)
        if not key or not secret: return False, BAAccountCheckConstants.accountCheck.needsCredentials
        ts, nonce = str(time.time_ns()), secrets.token_hex(16)
        payload = BAPatternConstants.NEWLINE.join([BAHttpConstants.METHOD_GET, BARouteConstants.External.Lbank.WALLET_BALANCE,
                                                   BAHttpConstants.QUERY_LBANK_WALLET_BALANCE, BAPatternConstants.EMPTY, ts, nonce])
        sign = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
        url = BAFieldConstants.HTTPS_OPENAPI_LBANK_COM + BARouteConstants.External.Lbank.WALLET_BALANCE + BAHttpConstants.QUERY_START + BAHttpConstants.QUERY_LBANK_WALLET_BALANCE
        headers = {BAHttpConstants.HEADER_LBANK_API_KEY: key, BAHttpConstants.HEADER_LBANK_TIMESTAMP: ts,
                   BAHttpConstants.HEADER_LBANK_NONCE: nonce, BAHttpConstants.HEADER_LBANK_SIGNATURE: sign}
        try:
            reply = BARestEngine.get_json(url, headers=headers)
            if int(reply.get(BAFieldConstants.CODE) or 0) != 200:
                return False, BAAccountCheckConstants.accountCheck.lbankError.fill(code=reply.get(BAFieldConstants.CODE), message=reply.get(BAFieldConstants.MESSAGE))[:200]
            rows = (reply.get(BAFieldConstants.DATA) or {}).get(BAFieldConstants.CURRENCY_WALLET_LIST) or []
            usdt = next((w for w in rows if w.get(BAFieldConstants.CURRENCY) == BAVocabularyConstants.USDT), None)
            return True, BAAccountCheckConstants.accountCheck.connectedBalance.fill(mode=BAAccountCheckConstants.accountCheck.mode.live,
                                                                                   balance=f"{float(usdt[BAFieldConstants.EQUITY]) if usdt else 0.0:,.2f}")
        except Exception as e:
            return False, f"{type(e).__name__}{BAPatternConstants.COLON_SPACE}{str(e)[:200]}"
