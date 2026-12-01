from pydantic import BaseModel


class LoginBody(BaseModel):
    login: str                               # user name or e-mail
    password: str


class PasswordBody(BaseModel):
    current_password: str
    new_password: str
