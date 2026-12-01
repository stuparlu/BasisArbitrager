from pydantic import BaseModel, StrictInt


class WatchNew(BaseModel):
    user_id: int; pair_id: int; exchange_ids: list[StrictInt]; min_gap_bps: float = 0


class WatchPatch(BaseModel):
    exchange_ids: list[StrictInt] | None = None; min_gap_bps: float | None = None; enabled: bool | None = None
