"""Request body of the `BASettingsPatchDto` route."""
from pydantic import BaseModel


class BASettingsPatchDto(BaseModel):
    values: dict
