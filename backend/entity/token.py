from dataclasses import dataclass

from .base import Entity


@dataclass
class Token(Entity):
    """A token on one chain (a DEX trades tokens, not venue symbols). Added by address; the adapter of that chain's exchange fills symbol and decimals."""
    BOOLS = ("enabled",)
    id: int
    chain: str
    address: str
    symbol: str
    decimals: int
    enabled: bool
    created_at: int
    markets_count: int = 0
