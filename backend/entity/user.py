from dataclasses import dataclass

from .base import Entity


@dataclass
class User(Entity):
    """A user plus the login data from user_auth (never the password hash: `has_password` only says whether one is set)."""
    BOOLS = ("is_admin", "is_active", "must_change_password", "has_password")

    id: int
    username: str
    created_at: int
    email: str | None = None
    is_admin: bool = False
    is_active: bool = False
    must_change_password: bool = False
    has_password: bool = False
    last_login_at: int | None = None
    accounts_count: int = 0
    watchlist_count: int = 0
