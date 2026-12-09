"""Request body of the `BAAccountsPatchDto` route."""
from pydantic import BaseModel


class BAAccountsPatchDto(BaseModel):
    label: str | None = None; is_demo: bool | None = None; enabled: bool | None = None
