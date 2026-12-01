from pydantic import BaseModel


class UsernameBody(BaseModel):
    username: str


class UserNew(BaseModel):
    username: str
    email: str | None = None
    password: str | None = None              # without one the user cannot log in until an admin sets it
    is_admin: bool = False


class UserPatch(BaseModel):
    """Only the fields that are present change; email null clears it."""
    username: str | None = None
    email: str | None = None
    is_admin: bool | None = None
    is_active: bool | None = None


class SetPasswordBody(BaseModel):
    new_password: str
