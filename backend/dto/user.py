from pydantic import BaseModel


class UsernameBody(BaseModel):
    username: str
