"""Request body of the `BAPairsMarketNewDto` route."""
from pydantic import BaseModel


class BAPairsMarketNewDto(BaseModel):
    exchange_id: int; market_type: str; market_symbol: str | None = None; base_token_id: int | None = None; quote_token_id: int | None = None; fee_taker_bps: float | None = None
