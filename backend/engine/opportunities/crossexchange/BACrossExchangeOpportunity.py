"""Cross-exchange opportunity: one pair on the exchanges the user picked — the `opportunities` row, its `cross_opportunities`
row and one `cross_opportunity_exchanges` row per exchange. Its markets are the pair's enabled markets on exactly those
exchanges; the repository read model already filtered them, so markets() needs no SQL of its own."""
from ....common.constants.BAVocabularyConstants import BAVocabularyConstants
from ..BAOpportunity import BAOpportunity


class BACrossExchangeOpportunity(BAOpportunity):
    """One pair on the exchanges the user selected."""
    type = BAVocabularyConstants.CROSS
