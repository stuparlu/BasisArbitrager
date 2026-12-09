"""Request body of the `BAReportsNewDto` route."""
from pydantic import BaseModel


class BAReportsNewDto(BaseModel):
    user_id: int
    name: str | None = None
    minutes: int | None = None            # last N minutes ...
    from_ts: int | None = None            # ... or an explicit period in unix ms
    to_ts: int | None = None
    min_net_bps: float = 0
