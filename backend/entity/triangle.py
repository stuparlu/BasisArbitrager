from dataclasses import dataclass

from .base import Entity


@dataclass
class TriangleWatch(Entity):
    """Triangular opportunity: exactly three spot markets of ONE exchange, picked by the user. Market 1 defines the
    start asset (its quote asset); both directions of the loop are priced."""
    BOOLS = ("enabled",)
    id: int
    user_id: int
    exchange_id: int
    market_1_id: int
    market_2_id: int
    market_3_id: int
    min_net_bps: float
    enabled: bool
    created_at: int
    exchange: str = ""

    @property
    def market_ids(self): return [self.market_1_id, self.market_2_id, self.market_3_id]
