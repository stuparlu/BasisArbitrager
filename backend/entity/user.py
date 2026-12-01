from dataclasses import dataclass

from .base import Entity


@dataclass
class User(Entity):
    id: int
    username: str
    created_at: int
    accounts_count: int = 0
    watchlist_count: int = 0
