"""Request body of the BAWatchlistNewDto route."""
from pydantic import BaseModel, StrictInt


class BAWatchlistNewDto(BaseModel):
    user_id: int; pair_id: int; exchange_ids: list[StrictInt]; min_gap_bps: float = 0
