"""Assets and edges: the vocabulary every arbitrage calculation shares.
An ASSET is a node, named by an asset key: a plain upper-case symbol for a CEX asset ('BTC') or `chain:address` for a token ('solana:So111...').
An EDGE is one directed swap `from_asset -> to_asset` at a venue, as quoted at one instant. A CEX market gives two edges (buy the base at the ask,
sell it at the bid), a DEX market two edges at the quoted size. Pure data and arithmetic: no I/O."""
from typing import NamedTuple

from ....common.constants.BAErrorsConstants import BAErrorsConstants

from ....common.dependencies.errors import BABadRequestError
from ....common.constants.BAFieldConstants import BAFieldConstants
from ....common.constants.BAPatternConstants import BAPatternConstants
from ....common.constants.BAVocabularyConstants import BAVocabularyConstants


def asset_key(symbol=None, *, chain=None, address=None):
    """'BTC' for a CEX asset (`asset_key("btc")`), 'solana:<address>' for a token (`asset_key(chain="solana", address=...)`)."""
    if chain or address:
        if not (chain and address) or symbol: raise BABadRequestError(BAErrorsConstants.errors.graph.tokenKey)
        return f"{chain.strip().lower()}{BAPatternConstants.COLON}{address.strip()}"
    if not symbol or not symbol.strip(): raise BABadRequestError(BAErrorsConstants.errors.graph.assetKey)
    return symbol.strip().upper()


def market_assets(m):
    """(base asset key, quote asset key) of a market dict: token keys for a DEX market (it is named by its tokens), symbols for any other.
    The same function the board edges and the triangular loop check use, so neither cares about the market type."""
    if m.get(BAFieldConstants.BASE_ADDRESS):
        return (asset_key(chain=m.get(BAFieldConstants.CHAIN), address=m[BAFieldConstants.BASE_ADDRESS]),
                asset_key(chain=m.get(BAFieldConstants.CHAIN), address=m[BAFieldConstants.QUOTE_ADDRESS]))
    return asset_key(m[BAFieldConstants.BASE_SYMBOL]), asset_key(m[BAFieldConstants.QUOTE_SYMBOL])


_TOKEN_SYMBOLS = ((BAFieldConstants.BASE_ADDRESS, BAFieldConstants.BASE_TOKEN_SYMBOL), (BAFieldConstants.QUOTE_ADDRESS, BAFieldConstants.QUOTE_TOKEN_SYMBOL))


def market_names(m):
    """{asset key: name to SHOW} for one market: the token SYMBOL for a DEX leg (the key itself is `chain:address`, unreadable), the pair symbol
    otherwise. Display only — every calculation keeps using `market_assets`."""
    out = {}
    for key, (addr_field, sym_field) in zip(market_assets(m), _TOKEN_SYMBOLS):
        out[key] = m.get(sym_field) or (m.get(BAFieldConstants.BASE_SYMBOL) if addr_field == BAFieldConstants.BASE_ADDRESS else m.get(BAFieldConstants.QUOTE_SYMBOL)) or key
    return out


def market_leg(m):
    """One market as it is shown: `market_symbol` when it has one, else `BASE/QUOTE` from the TOKEN symbols (a DEX pair is named by its
    addresses, so the pair symbols are not readable), falling back to the pair symbols."""
    base = m.get(BAFieldConstants.BASE_TOKEN_SYMBOL) or m[BAFieldConstants.BASE_SYMBOL]
    quote = m.get(BAFieldConstants.QUOTE_TOKEN_SYMBOL) or m[BAFieldConstants.QUOTE_SYMBOL]
    return m.get(BAFieldConstants.MARKET_SYMBOL) or f"{base}{BAPatternConstants.SLASH}{quote}"


class BAEvaluationEdge(NamedTuple):
    """Immutable (a NamedTuple: cheap to build, reports and history build millions of them)."""
    venue: str                       # exchange name
    from_asset: str
    to_asset: str
    rate: float                      # units of to_asset per 1 unit of from_asset, BEFORE fees and gas (> 0)
    fee_bps: float = 0.0             # taker fee of this swap
    gas_bps: float = 0.0             # network fee of this swap, already in bps of the quoted size (service/costs.py)
    max_in: float | None = None      # most from_asset this quote can take (top-of-book size); None = unknown
    ts: int | None = None            # when the quote was taken (unix ms); None = unknown
    max_age_ms: int | None = None    # older than this it is not used; None = no limit
    source: str = BAVocabularyConstants.TRANSPORT_REST             # ws | rest | quote
    market_id: int | None = None
    side: str = BAPatternConstants.EMPTY                   # 'buy' / 'sell' of the market's base asset (informational)


def buy_edge(m, base_asset, quote_asset, fee_bps=0.0, gas_bps=0.0, ts=None, max_age_ms=None, source=BAVocabularyConstants.TRANSPORT_REST):
    """Buy the market's base with its quote at the ask (a missing ask falls back to `price`), or None without a price. Depth is base coins."""
    ask = m.get(BAFieldConstants.ASK) or m.get(BAFieldConstants.PRICE)
    if not ask: return None
    ad = m.get(BAFieldConstants.ASK_DEPTH)
    return BAEvaluationEdge(m.get(BAFieldConstants.EXCHANGE, BAPatternConstants.EMPTY), quote_asset, base_asset, 1.0 / ask, fee_bps, gas_bps, None if ad is None else ask * ad, ts, max_age_ms, source, m.get(BAFieldConstants.ID), BAVocabularyConstants.BUY)


def sell_edge(m, base_asset, quote_asset, fee_bps=0.0, gas_bps=0.0, ts=None, max_age_ms=None, source=BAVocabularyConstants.TRANSPORT_REST):
    """Sell the market's base for its quote at the bid (a missing bid falls back to `price`), or None without a price."""
    bid = m.get(BAFieldConstants.BID) or m.get(BAFieldConstants.PRICE)
    if not bid: return None
    return BAEvaluationEdge(m.get(BAFieldConstants.EXCHANGE, BAPatternConstants.EMPTY), base_asset, quote_asset, bid, fee_bps, gas_bps, m.get(BAFieldConstants.BID_DEPTH), ts, max_age_ms, source, m.get(BAFieldConstants.ID), BAVocabularyConstants.SELL)


def market_edges(m, base_asset, quote_asset, *, fee_bps=0.0, gas_bps=0.0, ts=None, max_age_ms=None, source=BAVocabularyConstants.TRANSPORT_REST):
    """(buy edge quote -> base, sell edge base -> quote) of one market dict {bid, ask, price, bid_depth, ask_depth, exchange, id}; an edge is None when
    its price is missing."""
    return (buy_edge(m, base_asset, quote_asset, fee_bps, gas_bps, ts, max_age_ms, source), sell_edge(m, base_asset, quote_asset, fee_bps, gas_bps, ts, max_age_ms, source))
