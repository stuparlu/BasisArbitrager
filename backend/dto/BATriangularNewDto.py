"""Request body of the `BATriangularNewDto` route."""
from pydantic import BaseModel


class BATriangularNewDto(BaseModel):
    user_id: int | None = None; exchange_id: int; market_ids: list[int]; min_net_bps: float = 0
