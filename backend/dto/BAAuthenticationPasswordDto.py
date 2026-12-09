"""Request body of the `BAAuthenticationPasswordDto` route."""
from pydantic import BaseModel


class BAAuthenticationPasswordDto(BaseModel):
    current_password: str
    new_password: str
