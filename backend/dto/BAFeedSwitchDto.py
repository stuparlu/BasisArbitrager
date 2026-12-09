"""Request body of the `BAFeedSwitchDto` route."""
from pydantic import BaseModel


class BAFeedSwitchDto(BaseModel):
    enabled: bool
