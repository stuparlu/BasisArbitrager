from dataclasses import dataclass, field

from .base import Entity

MARKET_TYPES = ("spot", "perp", "dex")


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
    market_symbol: str | None   # the venue's own name of a CEX instrument (BTCUSDT); None for a DEX market, which names two tokens
    fee_taker_bps: float
    enabled: bool
    base_token_id: int | None = None
    quote_token_id: int | None = None
    symbol_label: str = ""       # what to show: market_symbol, or 'WETH/WBTC' for a DEX market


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
