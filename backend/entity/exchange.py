from dataclasses import dataclass

from .base import Entity


@dataclass
class Exchange(Entity):
    BOOLS = ("enabled", "stream_enabled")
    id: int
    name: str                 # fetcher key: 'jupiter', 'bybit'
    kind: str                 # 'cex' | 'dex'
    api_base: str
    enabled: bool
    created_at: int
    accounts_count: int = 0
    markets_count: int = 0
    stream_enabled: bool = False   # quotes come over the exchange's websocket feed (when the adapter can and feed.enabled is on)
    fetcher: bool = False     # set by the service: an adapter exists in engine/exchanges
    streamable: bool = False  # set by the service: the adapter can stream
    stream_state: str = "off" # set by the service: off | unsupported | connecting | live | stale | error
    stream_reason: str = ""   # set by the service: why a switched-on websocket is not streaming (feeds master switch, collector, exchange disabled)
