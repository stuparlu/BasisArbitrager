"""Builds the opportunity objects the collector works with: one object per row of the repository read model, chosen by the
row's `type` column (cross | triangular). The read model already carries the markets and the exchange/market ids, so no
object issues SQL of its own."""
from ...repository import BAOpportunitiesRepository as repo
from ...common.constants.BAFieldConstants import BAFieldConstants
from ...common.constants.BAVocabularyConstants import BAVocabularyConstants
from .crossexchange.BACrossExchangeOpportunity import BACrossExchangeOpportunity
from .triangular.BATriangularOpportunity import BATriangularOpportunity


def load(user_id=None, enabled_only=True):
    """Build the objects from the database, in the order the repository returns them."""
    return [BATriangularOpportunity(r) if r[BAFieldConstants.TYPE] == BAVocabularyConstants.TRIANGULAR else BACrossExchangeOpportunity(r)
            for r in repo.list_all(user_id, enabled_only=enabled_only)]
