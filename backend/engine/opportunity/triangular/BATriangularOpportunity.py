"""Triangular opportunity: three markets of ONE exchange, picked by the user — the `opportunities` row plus its
`triangular_opportunities` row (exchange_id and market_1..3 from pair_markets). The start asset is the quote asset of
market 1, so both directions are priced in it; no start asset is stored.

Its markets are the three `get_market` rows; what the card shows (labels, addresses, start asset) is built here, so the service only
asks the object for `view()`."""
from ....common.constants.BAFieldConstants import BAFieldConstants
from ....common.constants.BAPatternConstants import BAPatternConstants
from ....common.constants.BAVocabularyConstants import BAVocabularyConstants
from ....repository import BAQuotesRepository as quotes
from ...exchange import get as adapter
from ...monitoring.evaluation.BAEvaluationEdge import market_assets, market_leg, market_names
from ..BAOpportunity import BAOpportunity


class BATriangularOpportunity(BAOpportunity):
    """Three markets of one exchange, picked by the user."""
    type = BAVocabularyConstants.TRIANGULAR

    @property
    def market_ids(self): return [self.market_1_id, self.market_2_id, self.market_3_id]

    def markets(self):
        """The three markets (dicts from quotes.get_market), in the order the user picked them."""
        return [m for m in (quotes.get_market(i) for i in self.market_ids) if m]

    def view(self):
        """The API answer: the three legs with their labels/addresses AND their latest quote (bid and ask: either direction of the loop needs
        both sides), the start asset as the board keys it (`start_asset`) and as it is shown (`start_label`), and the tracker's latest result."""
        from ...monitoring.detection.BATriangularOpportunityDetector import triangular      # lazy: the detector imports this package
        ms = self.markets()
        return {BAFieldConstants.ID: self.id, BAFieldConstants.USER_ID: self.user_id, BAFieldConstants.EXCHANGE_ID: self.exchange_id,
                BAFieldConstants.EXCHANGE: self.exchange, BAFieldConstants.MARKET_1_ID: self.market_1_id,
                BAFieldConstants.MARKET_2_ID: self.market_2_id, BAFieldConstants.MARKET_3_ID: self.market_3_id,
                BAFieldConstants.MARKET_IDS: self.market_ids,
                BAFieldConstants.MARKETS: [self._market(m) for m in ms],
                BAFieldConstants.START_ASSET: market_assets(ms[0])[1] if ms else None,
                BAFieldConstants.START_LABEL: market_names(ms[0]).get(market_assets(ms[0])[1]) if ms else None,
                BAFieldConstants.MIN_NET_BPS: self.min_net_bps, BAFieldConstants.ENABLED: self.enabled,
                BAFieldConstants.RESULT: triangular.result(self.id)}

    @staticmethod
    def _market(m):
        """One leg as the detail modal shows it: what the market is named by (label, pair, addresses) plus the quote the loop is priced from —
        the same keys the cross-exchange modal's markets table reads (bid, ask, sizes, fee, age) so both tables share one frontend helper.
        `gas_bps`/`max_age_s` come from the venue's adapter, exactly as the scheduler sets them when it puts the edges on the board."""
        a = adapter(m.get(BAFieldConstants.EXCHANGE))
        return dict(id=m[BAFieldConstants.ID], label=market_leg(m), market_symbol=m.get(BAFieldConstants.MARKET_SYMBOL),
                    pair=f"{m[BAFieldConstants.BASE_SYMBOL]}{BAPatternConstants.SLASH}{m[BAFieldConstants.QUOTE_SYMBOL]}",
                    market_type=m.get(BAFieldConstants.MARKET_TYPE), exchange=m.get(BAFieldConstants.EXCHANGE),
                    addresses=BATriangularOpportunity._addresses(m),
                    bid=m.get(BAFieldConstants.BID), ask=m.get(BAFieldConstants.ASK), price=m.get(BAFieldConstants.PRICE),
                    bid_depth=m.get(BAFieldConstants.BID_DEPTH), ask_depth=m.get(BAFieldConstants.ASK_DEPTH),
                    fee_taker_bps=m.get(BAFieldConstants.FEE_TAKER_BPS), route=m.get(BAFieldConstants.ROUTE), impact_bps=m.get(BAFieldConstants.IMPACT_BPS),
                    gas_bps=a.gas_bps(m) if a else 0.0, max_age_s=a.max_age_s(m) if a else None, fetched_at=m.get(BAFieldConstants.FETCHED_AT))

    @staticmethod
    def _addresses(m):
        """`chain:base/quote` for a market that has token addresses, '' for a plain CEX market (shown in the detail modal)."""
        base, quote = m.get(BAFieldConstants.BASE_ADDRESS), m.get(BAFieldConstants.QUOTE_ADDRESS)
        if not base: return BAPatternConstants.EMPTY
        return f"{m.get(BAFieldConstants.CHAIN)}{BAPatternConstants.COLON}{base}{BAPatternConstants.SLASH}{quote}"
