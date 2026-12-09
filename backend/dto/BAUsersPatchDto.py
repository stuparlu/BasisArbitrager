"""Request body of the `BAUsersPatchDto` route."""
from pydantic import BaseModel


class BAUsersPatchDto(BaseModel):
    """Only the fields that are present change; email null clears it."""
    username: str | None = None
    email: str | None = None
    is_admin: bool | None = None
    is_active: bool | None = None
