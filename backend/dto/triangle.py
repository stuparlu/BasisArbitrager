from pydantic import BaseModel


class TriangleNew(BaseModel):
    user_id: int | None = None; exchange_id: int; market_ids: list[int]; min_net_bps: float = 0


class TrianglePatch(BaseModel):
    min_net_bps: float | None = None; enabled: bool | None = None
