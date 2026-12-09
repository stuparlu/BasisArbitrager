"""Request body of the `BATokensPatchDto` route."""
from pydantic import BaseModel


class BATokensPatchDto(BaseModel):
    enabled: bool | None = None
