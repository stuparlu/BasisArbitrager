"""Request body of the `BATokensNewDto` route."""
from pydantic import BaseModel


class BATokensNewDto(BaseModel):
    chain: str; address: str; exchange_id: int | None = None
