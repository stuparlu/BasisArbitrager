"""Request body of the `BAExchangesNewDto` route."""
from pydantic import BaseModel


class BAExchangesNewDto(BaseModel):
    name: str; kind: str; api_base: str; chain: str | None = None
