from dataclasses import dataclass, field

from .BABaseEntity import Entity
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.constants.BAVocabularyConstants import BAVocabularyConstants


@dataclass
class Exchange(Entity):
    BOOLS = (BAFieldConstants.ENABLED, BAFieldConstants.STREAM_ENABLED)
    id: int
    name: str                 # fetcher key: 'jupiter', 'bybit'
    kind: str                 # 'cex' | 'dex'
    api_base: str
    enabled: bool
    created_at: int
    chain: str | None = None  # set exactly for DEX venues ('solana', ...): the chain whose tokens its markets trade
    accounts_count: int = 0
    markets_count: int = 0
    stream_enabled: bool = False   # quotes come over the exchange's websocket feed (when the adapter can and feed.enabled is on)
    fetcher: bool = False     # set by the service: an adapter exists in engine/exchanges
    streamable: bool = False  # set by the service: the adapter can stream
    stream_state: str = BAVocabularyConstants.OFF_WORD # set by the service: off | unsupported | connecting | live | stale | error
    capabilities: list = field(default_factory=list)  # set by the service: what the adapter can do (swap_quote, bulk_book, stream)
    stream_reason: str = BAPatternConstants.EMPTY   # set by the service: why a switched-on websocket is not streaming (feeds master switch, collector, exchange disabled)
