"""Triangular opportunity: three markets of ONE exchange, picked by the user — the `opportunities` row plus its
`triangular_opportunities` row (exchange_id and market_1..3 from pair_markets). The start asset is the quote asset of
market 1, so both directions are priced in it; no start asset is stored.

Its markets are the three `get_market` rows; what the card shows (labels, addresses, start asset) is built here, so the service only
asks the object for `view()`."""
from ....common.constants.BAFieldConstants import BAFieldConstants
from ....common.constants.BAPatternConstants import BAPatternConstants
from ....common.constants.BAVocabularyConstants import BAVocabularyConstants
from ....repository import BAQuotesRepository as quotes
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
        """The API answer: the three markets with the labels/addresses the card and the modal show, the start asset as the board keys it
        (`start_asset`) and as it is shown (`start_label`), and the tracker's latest result."""
        from ...monitoring.detection.BATriangularOpportunityDetector import triangular      # lazy: the detector imports this package
        ms = self.markets()
        return {BAFieldConstants.ID: self.id, BAFieldConstants.USER_ID: self.user_id, BAFieldConstants.EXCHANGE_ID: self.exchange_id,
                BAFieldConstants.EXCHANGE: self.exchange, BAFieldConstants.MARKET_1_ID: self.market_1_id,
                BAFieldConstants.MARKET_2_ID: self.market_2_id, BAFieldConstants.MARKET_3_ID: self.market_3_id,
                BAFieldConstants.MARKET_IDS: self.market_ids,
                BAFieldConstants.MARKETS: [dict(id=m[BAFieldConstants.ID], label=market_leg(m), market_symbol=m[BAFieldConstants.MARKET_SYMBOL],
                                                pair=f"{m[BAFieldConstants.BASE_SYMBOL]}{BAPatternConstants.SLASH}{m[BAFieldConstants.QUOTE_SYMBOL]}",
                                                addresses=self._addresses(m)) for m in ms],
                BAFieldConstants.START_ASSET: market_assets(ms[0])[1] if ms else None,
                BAFieldConstants.START_LABEL: market_names(ms[0]).get(market_assets(ms[0])[1]) if ms else None,
                BAFieldConstants.MIN_NET_BPS: self.min_net_bps, BAFieldConstants.ENABLED: self.enabled,
                BAFieldConstants.RESULT: triangular.result(self.id)}

    @staticmethod
    def _addresses(m):
        """`chain:base/quote` for a market that has token addresses, '' for a plain CEX market (shown in the detail modal)."""
        base, quote = m.get(BAFieldConstants.BASE_ADDRESS), m.get(BAFieldConstants.QUOTE_ADDRESS)
        if not base: return BAPatternConstants.EMPTY
        return f"{m.get(BAFieldConstants.CHAIN)}{BAPatternConstants.COLON}{base}{BAPatternConstants.SLASH}{quote}"
