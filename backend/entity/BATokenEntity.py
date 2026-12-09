from dataclasses import dataclass

from .BABaseEntity import Entity
from ..common.constants.BAFieldConstants import BAFieldConstants


@dataclass
class Token(Entity):
    """A token on one chain (a DEX trades tokens, not venue symbols). Added by address; the adapter of that chain's exchange fills symbol and decimals."""
    BOOLS = (BAFieldConstants.ENABLED,)
    id: int
    chain: str
    address: str
    symbol: str
    decimals: int
    enabled: bool
    created_at: int
    markets_count: int = 0
