import json

import requests

from ....repository import BASettingsRepository as settings
from ..common.BAExchange import BAExchange
from ..common.BAHttp import get_json
from ....common.constants.BAErrorsConstants import BAErrorsConstants

from ....common.dependencies.errors import BABadRequestError, BAUpstreamError
from ....common.constants.BARouteConstants import BARouteConstants
from ....common.constants.BASettingKeyConstants import BASettingKeyConstants
from ....common.constants.BAFieldConstants import BAFieldConstants
from ....common.constants.BAPatternConstants import BAPatternConstants
from ....common.constants.BAVocabularyConstants import BAVocabularyConstants
from .BABinanceBook import BABinanceBook


class BABinance(BAExchange):
    """Spot only."""
    name = BAVocabularyConstants.BINANCE
    streamable = True

    @staticmethod
    def _spot_only(market_type):
        if market_type != BAVocabularyConstants.SPOT: raise BABadRequestError(BAErrorsConstants.errors.binance.spotOnly)

    def fetch(self, m):
        self._spot_only(m[BAFieldConstants.MARKET_TYPE])
        r = get_json(m[BAFieldConstants.API_BASE] + BARouteConstants.External.BABinance.TICKER, symbol=m[BAFieldConstants.MARKET_SYMBOL])
        bp, ap = float(r[BAFieldConstants.BID_PRICE]), float(r[BAFieldConstants.ASK_PRICE])
        return dict(bid=bp, ask=ap, price=(bp + ap) / 2, bid_depth=float(r[BAFieldConstants.BID_QTY]), ask_depth=float(r[BAFieldConstants.ASK_QTY]))     # sizes in coins at the best level

    batch = True

    def fetch_many(self, markets):
        """One bookTicker call with `symbols=[...]` per base url. If the venue rejects the list (one unknown symbol -> HTTP 400) that group falls back to one call per market."""
        groups, out = {}, {}
        for m in markets:
            try: self._spot_only(m[BAFieldConstants.MARKET_TYPE])
            except Exception as e: out[m[BAFieldConstants.ID]] = e; continue
            groups.setdefault(m[BAFieldConstants.API_BASE], []).append(m)
        for base, ms in groups.items():
            if len(ms) == 1: out.update(super().fetch_many(ms)); continue
            try: rows = {t[BAFieldConstants.SYMBOL]: t for t in get_json(base + BARouteConstants.External.BABinance.TICKER, symbols=json.dumps([m[BAFieldConstants.MARKET_SYMBOL] for m in ms], separators=(BAPatternConstants.COMMA, BAPatternConstants.COLON)))}
            except requests.HTTPError as e:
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
        r = get_json(m[BAFieldConstants.API_BASE] + BARouteConstants.External.BABinance.DEPTH, symbol=m[BAFieldConstants.MARKET_SYMBOL], limit=limit)
        return dict(kind=BAFieldConstants.ORDERBOOK, bids=[[float(p), float(q)] for p, q in r[BAFieldConstants.BIDS]][:depth], asks=[[float(p), float(q)] for p, q in r[BAFieldConstants.ASKS]][:depth])

    # ---- websocket feed: `<symbol>@bookTicker` (best bid/ask on every change) on the raw endpoint, topics added and removed with SUBSCRIBE / UNSUBSCRIBE
    _ids = 0

    def stream_group(self, m): return BAVocabularyConstants.SPOT if m[BAFieldConstants.MARKET_TYPE] == BAVocabularyConstants.SPOT else None

    def stream_url(self, group): return BAFieldConstants.WSS_STREAM_BINANCE_COM_9443_WS

    def stream_topic(self, m): return f"{m[BAFieldConstants.MARKET_SYMBOL].lower()}{BAVocabularyConstants.STREAM_BOOK_TICKER}"

    def stream_subscribe(self, topics, subscribe=True):
        n = settings.value(BAFieldConstants.FEED_BINANCE_SUBSCRIBE_BATCH); topics = sorted(topics); out = []
        for i in range(0, len(topics), n):
            BABinance._ids += 1; out.append(json.dumps({BAFieldConstants.METHOD: BAVocabularyConstants.WS_SUBSCRIBE if subscribe else BAVocabularyConstants.WS_UNSUBSCRIBE, BAFieldConstants.PARAMS: topics[i:i + n], BAFieldConstants.ID: BABinance._ids}))
        return out

    def stream_parse(self, raw):
        try: d = json.loads(raw)
        except ValueError: return []
        if not isinstance(d, dict) or BAFieldConstants.S not in d or BAFieldConstants.B not in d: return []          # subscribe acks are {"result": null, "id": n}
        try: bp, ap = float(d[BAFieldConstants.B]), float(d[BAFieldConstants.A]); bq, aq = float(d[BAFieldConstants.B_CAPITAL]), float(d[BAFieldConstants.A_CAPITAL])
        except (KeyError, TypeError, ValueError): return []
        return [(f"{d[BAFieldConstants.S].lower()}{BAVocabularyConstants.STREAM_BOOK_TICKER}", dict(bid=bp, ask=ap, price=(bp + ap) / 2, bid_depth=bq, ask_depth=aq))]

    def book_stream(self, m): return BABinanceBook(m[BAFieldConstants.MARKET_SYMBOL]) if m[BAFieldConstants.MARKET_TYPE] == BAVocabularyConstants.SPOT else None

    def validate(self, ex, market_type, symbol, quote, tokens=None):
        if market_type != BAVocabularyConstants.SPOT: raise BABadRequestError(BAErrorsConstants.errors.binance.marketsSpotOnly)
        r = requests.get(ex.api_base + BARouteConstants.External.BABinance.TICKER, params=dict(symbol=symbol), timeout=settings.value(BASettingKeyConstants.HTTP_TIMEOUT_S))
        if r.status_code in (400, 404): raise BABadRequestError(BAErrorsConstants.errors.binance.noSymbol, symbol=symbol)
        r.raise_for_status()
