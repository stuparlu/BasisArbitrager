from pydantic import BaseModel


class Settings(BaseModel):
    collecting: bool | None = None
    interval_s: int | None = None
    history_days: int | None = None
