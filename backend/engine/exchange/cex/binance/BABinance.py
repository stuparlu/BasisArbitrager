import json

from ...common.cex.BACexExchange import BACexExchange
from ...common.BARestEngine import BARestEngine, HTTPError
from .....common.constants.BAErrorsConstants import BAErrorsConstants

from .....common.dependencies.errors import BABadRequestError, BAUpstreamError
from .....common.constants.BARouteConstants import BARouteConstants
from .....common.constants.BASettingKeyConstants import BASettingKeyConstants
from .....common.constants.BAFieldConstants import BAFieldConstants
from .....common.constants.BAPatternConstants import BAPatternConstants
from .....common.constants.BAVocabularyConstants import BAVocabularyConstants


class BABinance(BACexExchange):
    """Spot only."""
    name = BAVocabularyConstants.BINANCE

    @staticmethod
    def _spot_only(market_type):
        if market_type != BAVocabularyConstants.SPOT: raise BABadRequestError(BAErrorsConstants.errors.binance.spotOnly)

    def fetch(self, m):
        self._spot_only(m[BAFieldConstants.MARKET_TYPE])
        r = BARestEngine.get_json(m[BAFieldConstants.API_BASE] + BARouteConstants.External.Binance.TICKER, symbol=m[BAFieldConstants.MARKET_SYMBOL])
        bp, ap = float(r[BAFieldConstants.BID_PRICE]), float(r[BAFieldConstants.ASK_PRICE])
        return dict(bid=bp, ask=ap, price=(bp + ap) / 2, bid_depth=float(r[BAFieldConstants.BID_QTY]), ask_depth=float(r[BAFieldConstants.ASK_QTY]))     # sizes in coins at the best level

    def fetch_many(self, markets):
        """One bookTicker call with `symbols=[...]` per base url. If the venue rejects the list (one unknown symbol -> HTTP 400) that group falls back to one call per market."""
        groups, out = {}, {}
        for m in markets:
            try: self._spot_only(m[BAFieldConstants.MARKET_TYPE])
            except Exception as e: out[m[BAFieldConstants.ID]] = e; continue
            groups.setdefault(m[BAFieldConstants.API_BASE], []).append(m)
        for base, ms in groups.items():
            if len(ms) == 1: out.update(super().fetch_many(ms)); continue
            try: rows = {t[BAFieldConstants.SYMBOL]: t for t in BARestEngine.get_json(base + BARouteConstants.External.Binance.TICKER, symbols=json.dumps([m[BAFieldConstants.MARKET_SYMBOL] for m in ms], separators=(BAPatternConstants.COMMA, BAPatternConstants.COLON)))}
            except HTTPError as e:
                if e.response is None or e.response.status_code != 400:
                    for m in ms: out[m[BAFieldConstants.ID]] = e
                else: out.update(super().fetch_many(ms))
                continue
            except Exception as e:
                for m in ms: out[m[BAFieldConstants.ID]] = e
                continue
            for m in ms:
                r = rows.get(m[BAFieldConstants.MARKET_SYMBOL])
                try:
                    if r is None: raise BAUpstreamError(BAErrorsConstants.errors.books.symbolMissing, venue=self.name, symbol=m[BAFieldConstants.MARKET_SYMBOL])
                    bp, ap = float(r[BAFieldConstants.BID_PRICE]), float(r[BAFieldConstants.ASK_PRICE])
                    out[m[BAFieldConstants.ID]] = dict(bid=bp, ask=ap, price=(bp + ap) / 2, bid_depth=float(r[BAFieldConstants.BID_QTY]), ask_depth=float(r[BAFieldConstants.ASK_QTY]))
                except Exception as e: out[m[BAFieldConstants.ID]] = e
        return out

    def book(self, m, depth):
        self._spot_only(m[BAFieldConstants.MARKET_TYPE])
        limit = next(l for l in (5, 10, 20, 50, 100, 500) if l >= depth)
        r = BARestEngine.get_json(m[BAFieldConstants.API_BASE] + BARouteConstants.External.Binance.DEPTH, symbol=m[BAFieldConstants.MARKET_SYMBOL], limit=limit)
        return self._book(r[BAFieldConstants.BIDS], r[BAFieldConstants.ASKS], depth)

    def validate(self, ex, market_type, symbol, quote, tokens=None):
        if market_type != BAVocabularyConstants.SPOT: raise BABadRequestError(BAErrorsConstants.errors.binance.marketsSpotOnly)
        r = BARestEngine.request(ex.api_base + BARouteConstants.External.Binance.TICKER, params=dict(symbol=symbol))
        if r.status_code in (400, 404): raise BABadRequestError(BAErrorsConstants.errors.binance.noSymbol, symbol=symbol)
        r.raise_for_status()
