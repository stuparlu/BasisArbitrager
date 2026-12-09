from dataclasses import dataclass

from .BABaseEntity import Entity
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.constants.BAVocabularyConstants import BAVocabularyConstants


@dataclass
class Watch(Entity):
    """What a user watches: one row per (user, pair) with the exchanges to compare."""
    BOOLS = (BAFieldConstants.ENABLED,)
    id: int
    user_id: int
    pair_id: int
    exchange_ids: list
    min_gap_bps: float
    enabled: bool
    created_at: int
    pair: str = BAPatternConstants.EMPTY
    type: str = BAVocabularyConstants.CROSS
