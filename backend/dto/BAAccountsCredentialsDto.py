"""Request body of the `BAAccountsCredentialsDto` route."""
from pydantic import BaseModel


class BAAccountsCredentialsDto(BaseModel):
    credentials: dict[str, str]
