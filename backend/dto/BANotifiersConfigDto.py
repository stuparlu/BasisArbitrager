"""Request body of the `BANotifiersConfigDto` route."""
from pydantic import BaseModel


class BANotifiersConfigDto(BaseModel):
    config: dict[str, str]
