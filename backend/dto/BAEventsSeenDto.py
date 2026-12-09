"""Request body of the `BAEventsSeenDto` route."""
from pydantic import BaseModel


class BAEventsSeenDto(BaseModel):
    user_id: int | None = None
