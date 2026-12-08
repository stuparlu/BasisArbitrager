from pydantic import BaseModel


class EventsSeen(BaseModel):
    user_id: int | None = None
