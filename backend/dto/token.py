from pydantic import BaseModel


class TokenNew(BaseModel):
    chain: str; address: str; exchange_id: int | None = None


class TokenPatch(BaseModel):
    enabled: bool | None = None
