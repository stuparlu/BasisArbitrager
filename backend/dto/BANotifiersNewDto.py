"""Request body of the `BANotifiersNewDto` route."""
from pydantic import BaseModel


class BANotifiersNewDto(BaseModel):
    name: str; service: str; config: dict[str, str]
