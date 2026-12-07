"""Assets and edges: the vocabulary every arbitrage calculation shares (docs/dex-arbitrage-plan.md section 4).
An ASSET is a node, named by an asset key: a plain upper-case symbol for a CEX asset ('BTC') or `chain:address` for a token ('solana:So111...').
An EDGE is one directed swap `from_asset -> to_asset` at a venue, as quoted at one instant. A CEX market gives two edges (buy the base at the ask,
sell it at the bid), a DEX market two edges at the quoted size. Pure data and arithmetic: no I/O."""
from typing import NamedTuple


def asset_key(symbol=None, *, chain=None, address=None):
    """'BTC' for a CEX asset (`asset_key("btc")`), 'solana:<address>' for a token (`asset_key(chain="solana", address=...)`)."""
    if chain or address:
        if not (chain and address) or symbol: raise ValueError("a token key needs chain and address, and no symbol")
        return f"{chain.strip().lower()}:{address.strip()}"
    if not symbol or not symbol.strip(): raise ValueError("an asset key needs a symbol")
    return symbol.strip().upper()


class Edge(NamedTuple):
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
    source: str = "rest"             # ws | rest | quote
    market_id: int | None = None
    side: str = ""                   # 'buy' / 'sell' of the market's base asset (informational)


def buy_edge(m, base_asset, quote_asset, fee_bps=0.0, gas_bps=0.0, ts=None, max_age_ms=None, source="rest"):
    """Buy the market's base with its quote at the ask (a missing ask falls back to `price`), or None without a price. Depth is base coins."""
    ask = m.get("ask") or m.get("price")
    if not ask: return None
    ad = m.get("ask_depth")
    return Edge(m.get("exchange", ""), quote_asset, base_asset, 1.0 / ask, fee_bps, gas_bps, None if ad is None else ask * ad, ts, max_age_ms, source, m.get("id"), "buy")


def sell_edge(m, base_asset, quote_asset, fee_bps=0.0, gas_bps=0.0, ts=None, max_age_ms=None, source="rest"):
    """Sell the market's base for its quote at the bid (a missing bid falls back to `price`), or None without a price."""
    bid = m.get("bid") or m.get("price")
    if not bid: return None
    return Edge(m.get("exchange", ""), base_asset, quote_asset, bid, fee_bps, gas_bps, m.get("bid_depth"), ts, max_age_ms, source, m.get("id"), "sell")


def market_edges(m, base_asset, quote_asset, *, fee_bps=0.0, gas_bps=0.0, ts=None, max_age_ms=None, source="rest"):
    """(buy edge quote -> base, sell edge base -> quote) of one market dict {bid, ask, price, bid_depth, ask_depth, exchange, id}; an edge is None when
    its price is missing."""
    return (buy_edge(m, base_asset, quote_asset, fee_bps, gas_bps, ts, max_age_ms, source), sell_edge(m, base_asset, quote_asset, fee_bps, gas_bps, ts, max_age_ms, source))
