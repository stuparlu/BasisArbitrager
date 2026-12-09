"""Request body of the `BAMarketsPatchDto` route."""
from pydantic import BaseModel


class BAMarketsPatchDto(BaseModel):
    fee_taker_bps: float | None = None; enabled: bool | None = None; market_symbol: str | None = None
