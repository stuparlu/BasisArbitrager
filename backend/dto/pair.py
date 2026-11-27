from pydantic import BaseModel


class MarketNew(BaseModel):
    exchange_id: int; market_type: str; market_symbol: str; fee_taker_bps: float | None = None


class PairNew(BaseModel):
    base: str; quote: str; markets: list[MarketNew] = []


class MarketPatch(BaseModel):
    fee_taker_bps: float | None = None; enabled: bool | None = None; market_symbol: str | None = None
