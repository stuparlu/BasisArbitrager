from dataclasses import dataclass, field

from .BABaseEntity import Entity
from ..common.constants.BAFieldConstants import BAFieldConstants


@dataclass
class Exchange(Entity):
    BOOLS = (BAFieldConstants.ENABLED,)
    id: int
    name: str                 # fetcher key: 'jupiter', 'bybit'
    kind: str                 # 'cex' | 'dex'
    api_base: str
    enabled: bool
    created_at: int
    chain: str | None = None  # set exactly for DEX venues ('solana', ...): the chain whose tokens its markets trade
    accounts_count: int = 0
    markets_count: int = 0
    fetcher: bool = False     # set by the service: an adapter exists in engine/exchange
    capabilities: list = field(default_factory=list)  # set by the service: what the adapter can do (swap_quote, bulk_book)
