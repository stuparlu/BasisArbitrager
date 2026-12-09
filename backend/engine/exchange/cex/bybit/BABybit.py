import hashlib, hmac, time

from ...common.cex.BACexExchange import BACexExchange
from ...common.BARestEngine import BARestEngine
from .....common.constants.BAAccountCheckConstants import BAAccountCheckConstants
from .....common.constants.BAErrorsConstants import BAErrorsConstants

from .....common.dependencies.errors import BABadRequestError, BAUpstreamError
from .....common.constants.BARouteConstants import BARouteConstants
from .....common.constants.BASettingKeyConstants import BASettingKeyConstants
from .....common.constants.BAFieldConstants import BAFieldConstants
from .....common.constants.BAHttpConstants import BAHttpConstants
from .....common.constants.BAPatternConstants import BAPatternConstants
from .....common.constants.BAVocabularyConstants import BAVocabularyConstants


class BABybit(BACexExchange):
    name = BAVocabularyConstants.BYBIT

    @staticmethod
    def _category(m): return BAVocabularyConstants.SPOT if m[BAFieldConstants.MARKET_TYPE] == BAVocabularyConstants.SPOT else BAVocabularyConstants.LINEAR

    def fetch(self, m):
        r = BARestEngine.get_json(m[BAFieldConstants.API_BASE] + BARouteConstants.External.Bybit.ORDERBOOK, category=self._category(m), symbol=m[BAFieldConstants.MARKET_SYMBOL], limit=1)[BAFieldConstants.RESULT]
        if not r[BAFieldConstants.B] or not r[BAFieldConstants.A]: raise BAUpstreamError(BAErrorsConstants.errors.books.emptyBook, venue=self.name)
        (bp, bq), (ap, aq) = r[BAFieldConstants.B][0], r[BAFieldConstants.A][0]
        bp, ap = float(bp), float(ap)
        return dict(bid=bp, ask=ap, price=(bp + ap) / 2, bid_depth=float(bq), ask_depth=float(aq))      # depth in coins at the best level

    def fetch_many(self, markets):
        """One /v5/market/tickers call per (base url, category) answers every market of that group; a group of one uses the plain fetch."""
        groups, out = {}, {}
        for m in markets: groups.setdefault((m[BAFieldConstants.API_BASE], self._category(m)), []).append(m)
        for (base, cat), ms in groups.items():
            if len(ms) == 1: out.update(super().fetch_many(ms)); continue
            try: rows = {t[BAFieldConstants.SYMBOL]: t for t in BARestEngine.get_json(base + BARouteConstants.External.Bybit.TICKERS, category=cat)[BAFieldConstants.RESULT][BAFieldConstants.LIST]}
            except Exception as e:
                for m in ms: out[m[BAFieldConstants.ID]] = e
                continue
            for m in ms:
                t = rows.get(m[BAFieldConstants.MARKET_SYMBOL])
                try:
                    if t is None: raise BAUpstreamError(BAErrorsConstants.errors.books.symbolMissing, venue=self.name, symbol=m[BAFieldConstants.MARKET_SYMBOL])
                    if not t.get(BAFieldConstants.BID1_PRICE) or not t.get(BAFieldConstants.ASK1_PRICE): raise BAUpstreamError(BAErrorsConstants.errors.books.emptyBook, venue=self.name)
                    bp, ap = float(t[BAFieldConstants.BID1_PRICE]), float(t[BAFieldConstants.ASK1_PRICE])
                    out[m[BAFieldConstants.ID]] = dict(bid=bp, ask=ap, price=(bp + ap) / 2, bid_depth=float(t[BAFieldConstants.BID1_SIZE]), ask_depth=float(t[BAFieldConstants.ASK1_SIZE]))
                except Exception as e: out[m[BAFieldConstants.ID]] = e
        return out

    def book(self, m, depth):
        r = BARestEngine.get_json(m[BAFieldConstants.API_BASE] + BARouteConstants.External.Bybit.ORDERBOOK, category=self._category(m), symbol=m[BAFieldConstants.MARKET_SYMBOL], limit=min(depth, 200))[BAFieldConstants.RESULT]
        return self._book(r[BAFieldConstants.B], r[BAFieldConstants.A], depth)

    def validate(self, ex, market_type, symbol, quote, tokens=None):
        if market_type not in (BAVocabularyConstants.SPOT, BAVocabularyConstants.PERP): raise BABadRequestError(BAErrorsConstants.errors.bybit.marketTypes)
        r = BARestEngine.get_json(ex.api_base + BARouteConstants.External.Bybit.TICKERS, category=BAVocabularyConstants.SPOT if market_type == BAVocabularyConstants.SPOT else BAVocabularyConstants.LINEAR, symbol=symbol)
        if r.get(BAFieldConstants.RET_CODE) != 0 or not (r.get(BAFieldConstants.RESULT) or {}).get(BAFieldConstants.LIST): raise BABadRequestError(BAErrorsConstants.errors.bybit.noSymbol, market_type=market_type, symbol=symbol)

    def check_account(self, credentials, is_demo):
        """Signed GET /v5/account/wallet-balance (read-only)."""
        key, secret = credentials.get(BAFieldConstants.API_KEY), credentials.get(BAFieldConstants.API_SECRET)
        if not key or not secret: return False, BAAccountCheckConstants.accountCheck.needsCredentials
        base = BAFieldConstants.HTTPS_API_DEMO_BYBIT_COM if is_demo else BAFieldConstants.HTTPS_API_BYBIT_COM
        ts, recv, qs = str(int(time.time() * 1000)), BAPatternConstants.FIVE_THOUSAND, BAHttpConstants.QUERY_BYBIT_UNIFIED_ACCOUNT
        sign = hmac.new(secret.encode(), (ts + key + recv + qs).encode(), hashlib.sha256).hexdigest()
        try:
            r = BARestEngine.request(base + BARouteConstants.External.Bybit.WALLET_BALANCE + qs,
                                     headers={BAHttpConstants.HEADER_BYBIT_API_KEY: key, BAHttpConstants.HEADER_BYBIT_TIMESTAMP: ts, BAHttpConstants.HEADER_BYBIT_RECV_WINDOW: recv, BAHttpConstants.HEADER_BYBIT_SIGN: sign}).json()
            if r.get(BAFieldConstants.RET_CODE) != 0: return False, BAAccountCheckConstants.accountCheck.bybitError.fill(code=r.get(BAFieldConstants.RET_CODE), message=r.get(BAFieldConstants.RET_MSG))[:200]
            return True, BAAccountCheckConstants.accountCheck.connected.fill(mode=BAAccountCheckConstants.accountCheck.mode.demo if is_demo else BAAccountCheckConstants.accountCheck.mode.live, equity=f"{float(r[BAFieldConstants.RESULT][BAFieldConstants.LIST][0][BAFieldConstants.TOTAL_EQUITY]):,.2f}")
        except Exception as e:
            return False, f"{type(e).__name__}{BAPatternConstants.COLON_SPACE}{str(e)[:200]}"
