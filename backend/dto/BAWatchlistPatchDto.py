"""Request body of the BAWatchlistPatchDto route."""
from pydantic import BaseModel, StrictInt


class BAWatchlistPatchDto(BaseModel):
    exchange_ids: list[StrictInt] | None = None; min_gap_bps: float | None = None; enabled: bool | None = None
