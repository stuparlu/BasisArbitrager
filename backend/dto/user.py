from pydantic import BaseModel


class NameBody(BaseModel):
    name: str
