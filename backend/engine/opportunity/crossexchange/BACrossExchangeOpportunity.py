"""Cross-exchange opportunity: one pair on the exchanges the user picked — the `opportunities` row, its `cross_opportunities` row
and one `cross_opportunity_exchanges` row per exchange. Its markets are the pair's enabled markets on exactly those exchanges; the
repository read model already filtered them, so markets() needs no SQL of its own."""
from ....common.constants.BAFieldConstants import BAFieldConstants
from ....common.constants.BAVocabularyConstants import BAVocabularyConstants
from ..BAOpportunity import BAOpportunity


class BACrossExchangeOpportunity(BAOpportunity):
    """One pair on the exchanges the user selected."""
    type = BAVocabularyConstants.CROSS

    def view(self):
        """The API answer: `min_gap_bps`, `pair` and `exchange_ids` keep the names the UI was built with (the column is `min_net_bps`)."""
        return {BAFieldConstants.ID: self.id, BAFieldConstants.USER_ID: self.user_id, BAFieldConstants.PAIR_ID: self.pair_id,
                BAFieldConstants.EXCHANGE_IDS: list(self.row.get(BAFieldConstants.EXCHANGE_IDS) or []),
                BAFieldConstants.MIN_GAP_BPS: self.min_net_bps, BAFieldConstants.ENABLED: self.enabled,
                BAFieldConstants.CREATED_AT: self.created_at, BAFieldConstants.PAIR: self.pair, BAFieldConstants.TYPE: self.type}
