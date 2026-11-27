from dataclasses import dataclass, field

from .base import Entity

MARKET_TYPES = ("spot", "perp", "dex")
DEFAULT_FEE = {"dex": 0.0, "spot": 10.0, "perp": 5.5}     # taker fee in bps, used when none is given


@dataclass
class PairMarket(Entity):
    """Where a pair trades: one market on one exchange."""
    BOOLS = ("enabled",)
    id: int
    pair_id: int
    exchange_id: int
    exchange: str
    kind: str
    api_base: str
    market_type: str
    market_symbol: str
    fee_taker_bps: float
    enabled: bool


@dataclass
class Pair(Entity):
    id: int
    base_symbol: str
    quote_symbol: str
    supported_exchanges: list
    created_at: int
    name: str = ""
    markets: list = field(default_factory=list)
    watchers: int = 0
