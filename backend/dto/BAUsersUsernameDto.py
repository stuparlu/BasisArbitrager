"""Request body of the `BAUsersUsernameDto` route."""
from pydantic import BaseModel


class BAUsersUsernameDto(BaseModel):
    username: str
