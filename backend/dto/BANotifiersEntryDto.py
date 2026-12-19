"""Request body of the `BANotifiersEntryDto` route."""
from pydantic import BaseModel


class BANotifiersEntryDto(BaseModel):
    notifier_id: int; address: str
