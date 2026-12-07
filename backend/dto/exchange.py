from pydantic import BaseModel


class ExchangeNew(BaseModel):
    name: str; kind: str; api_base: str; chain: str | None = None


class ExchangePatch(BaseModel):
    enabled: bool | None = None; api_base: str | None = None; kind: str | None = None; stream_enabled: bool | None = None; chain: str | None = None
