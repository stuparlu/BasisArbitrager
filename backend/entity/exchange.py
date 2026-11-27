from dataclasses import dataclass

from .base import Entity


@dataclass
class Exchange(Entity):
    BOOLS = ("enabled",)
    id: int
    name: str                 # fetcher key: 'jupiter', 'bybit'
    kind: str                 # 'cex' | 'dex'
    api_base: str
    enabled: bool
    created_at: int
    accounts_count: int = 0
    markets_count: int = 0
    fetcher: bool = False     # set by the service: an adapter exists in engine/exchanges
