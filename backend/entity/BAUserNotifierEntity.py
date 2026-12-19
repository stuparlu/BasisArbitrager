from dataclasses import dataclass

from .BABaseEntity import Entity


@dataclass
class UserNotifier(Entity):
    """One address a user added for a notifier: the target the user typed in their own settings."""
    id: int
    user_id: int
    notifier_id: int
    address: str
    created_at: int
