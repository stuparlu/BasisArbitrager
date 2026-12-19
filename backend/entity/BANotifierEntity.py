from dataclasses import dataclass, field

from .BABaseEntity import Entity
from ..common.constants.BAFieldConstants import BAFieldConstants


@dataclass
class Notifier(Entity):
    """An admin-defined notification target: a name, the service (a handler's service name) and that service's config values."""
    BOOLS = (BAFieldConstants.ENABLED,)
    id: int
    name: str
    service: str
    enabled: bool
    created_at: int
    config: dict = field(default_factory=dict)
    users_count: int = 0
