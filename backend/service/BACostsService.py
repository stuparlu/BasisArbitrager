"""Costs and limits of one market that are not the user's per-market fee: the network fee of a DEX swap, and how old a quote may be."""
from ..engine import exchanges as adapters
from ..engine.exchanges.common import BADexExchange
from ..repository.BASettingsRepository import BASettingsRepository as settings
from ..common.constants.BASettingKeyConstants import BASettingKeyConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAVocabularyConstants import BAVocabularyConstants


def _dex(m):
    a = adapters.get(m[BAFieldConstants.EXCHANGE])
    return a if m[BAFieldConstants.MARKET_TYPE] == BAVocabularyConstants.DEX and isinstance(a, BADexExchange) else None


def gas_bps(m):
    """Network fee of one swap on this market in bps of the quote size (`dex.<exchange>.gas_usd` / `quote_usd`); 0 for a CEX market. Folded into the net gap."""
    a = _dex(m)
    return a.gas_bps(m) if a else 0.0


def all_in_bps(m):
    """Taker fee plus gas of a market: what one side of a route costs in the net gap."""
    return m[BAFieldConstants.FEE_TAKER_BPS] + gas_bps(m)


def max_age_s(m):
    """Seconds a quote of this market stays usable: the DEX's own `dex.<exchange>.max_quote_age_s` when set (> 0), else the global collector.max_quote_age_s (0 = no limit)."""
    a = adapters.get(m[BAFieldConstants.EXCHANGE])
    return a.max_age_s(m) if a else settings.value(BASettingKeyConstants.COLLECTOR_MAX_QUOTE_AGE_S)
