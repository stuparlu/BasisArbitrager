"""Builds the opportunity objects every consumer works with: one object per row of the repository read model, chosen by the row's
`type` column (cross | triangular). The read model already carries the markets and the exchange/market ids, so no object issues SQL
of its own for them."""
from ...repository import BAOpportunitiesRepository as repo
from ...common.constants.BAFieldConstants import BAFieldConstants
from ...common.constants.BAVocabularyConstants import BAVocabularyConstants
from .crossexchange.BACrossExchangeOpportunity import BACrossExchangeOpportunity
from .triangular.BATriangularOpportunity import BATriangularOpportunity

_CLASSES = {BAVocabularyConstants.TRIANGULAR: BATriangularOpportunity, BAVocabularyConstants.CROSS: BACrossExchangeOpportunity}


def build(row):
    """The object for one read-model row."""
    return _CLASSES.get(row.get(BAFieldConstants.TYPE), BACrossExchangeOpportunity)(row)


def load(user_id=None, enabled_only=True, type=None):
    """Every opportunity of that user (and type), in the order the repository returns them."""
    return [build(r) for r in repo.list_all(user_id, type=type, enabled_only=enabled_only)]


def get(oid):
    """One opportunity by id, or None (the ownership checks read its `user_id`)."""
    row = repo.get(oid)
    return build(row) if row else None
