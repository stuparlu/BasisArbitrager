from dataclasses import dataclass


@dataclass(frozen=True)
class BADexExchangeSwapQuote:
    """One swap quote of a DEX source (what `quote_swap` returns). Amounts are integers in the tokens' base units.
    The USD values are the source's own valuation of the two sides (None when it gives none)."""
    amount_in: int
    amount_out: int
    in_usd: float | None = None
    out_usd: float | None = None
    price_impact_bps: float | None = None       # negative = the quote is worse than the reference price
    fee_bps: float | None = None                # platform fee of the source, ALREADY inside amount_out
    router: str | None = None
    swap_type: str | None = None
    gasless: bool | None = None
    request_id: str | None = None               # kept for the order path later (a quote is not executed, see docs/dex-arbitrage-plan.md 3.7)
    ts: int = 0                                 # when it was received (ms)
