from dataclasses import dataclass

from .BABaseEntity import Entity
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAPatternConstants import BAPatternConstants


@dataclass
class TriangleWatch(Entity):
    """Triangular opportunity: exactly three spot markets of ONE exchange, picked by the user. Market 1 defines the
    start asset (its quote asset); both directions of the loop are priced."""
    BOOLS = (BAFieldConstants.ENABLED,)
    id: int
    user_id: int
    exchange_id: int
    market_1_id: int
    market_2_id: int
    market_3_id: int
    min_net_bps: float
    enabled: bool
    created_at: int
    exchange: str = BAPatternConstants.EMPTY

    @property
    def market_ids(self): return [self.market_1_id, self.market_2_id, self.market_3_id]
