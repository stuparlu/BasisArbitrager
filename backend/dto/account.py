from pydantic import BaseModel


class AccountNew(BaseModel):
    user_id: int; exchange_id: int; label: str; is_demo: bool = False


class AccountPatch(BaseModel):
    label: str | None = None; is_demo: bool | None = None; enabled: bool | None = None


class CredsBody(BaseModel):
    credentials: dict[str, str]
