"""Request body of the `BAExchangesPatchDto` route."""
from pydantic import BaseModel


class BAExchangesPatchDto(BaseModel):
    enabled: bool | None = None; api_base: str | None = None; kind: str | None = None; chain: str | None = None
