"""Request body of the `BAAccountsNewDto` route."""
from pydantic import BaseModel


class BAAccountsNewDto(BaseModel):
    user_id: int; exchange_id: int; label: str; is_demo: bool = False
