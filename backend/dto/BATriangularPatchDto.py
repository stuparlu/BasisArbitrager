"""Request body of the `BATriangularPatchDto` route."""
from pydantic import BaseModel


class BATriangularPatchDto(BaseModel):
    min_net_bps: float | None = None; enabled: bool | None = None
