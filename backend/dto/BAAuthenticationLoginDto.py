"""Request body of the `BAAuthenticationLoginDto` route."""
from pydantic import BaseModel


class BAAuthenticationLoginDto(BaseModel):
    login: str                               # user name or e-mail
    password: str
