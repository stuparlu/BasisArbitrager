"""Triangular opportunity: three spot markets of ONE exchange, picked by the user — the `opportunities` row plus its
`triangular_opportunities` row (exchange_id and market_1..3 from pair_markets). The start asset is the quote asset of
market 1, so both directions are priced in it; no start asset is stored."""
from ....common.constants.BAVocabularyConstants import BAVocabularyConstants
from ..BAOpportunity import BAOpportunity


class BATriangularOpportunity(BAOpportunity):
    """Three spot markets of one exchange, picked by the user."""
    type = BAVocabularyConstants.TRIANGULAR
