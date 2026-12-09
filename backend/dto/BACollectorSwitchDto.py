"""Request body of the `BACollectorSwitchDto` route."""
from pydantic import BaseModel


class BACollectorSwitchDto(BaseModel):
    collecting: bool
