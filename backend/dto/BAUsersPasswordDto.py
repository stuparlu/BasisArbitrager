"""Request body of the `BAUsersPasswordDto` route."""
from pydantic import BaseModel


class BAUsersPasswordDto(BaseModel):
    new_password: str
