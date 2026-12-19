"""Request body of the `BANotifiersPatchDto` route."""
from pydantic import BaseModel


class BANotifiersPatchDto(BaseModel):
    name: str | None = None; enabled: bool | None = None
