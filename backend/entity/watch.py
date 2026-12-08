from dataclasses import dataclass

from .base import Entity


@dataclass
class Watch(Entity):
    """What a user watches: one row per (user, pair) with the exchanges to compare."""
    BOOLS = ("enabled",)
    id: int
    user_id: int
    pair_id: int
    exchange_ids: list
    min_gap_bps: float
    enabled: bool
    created_at: int
    pair: str = ""
    type: str = "cross"
