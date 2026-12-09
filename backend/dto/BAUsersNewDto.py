"""Request body of the `BAUsersNewDto` route."""
from pydantic import BaseModel


class BAUsersNewDto(BaseModel):
    username: str
    email: str | None = None
    password: str | None = None              # without one the user cannot log in until an admin sets it
    is_admin: bool = False
