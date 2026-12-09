from dataclasses import dataclass, field

from .BABaseEntity import Entity
from ..common.constants.BAFieldConstants import BAFieldConstants


@dataclass
class Account(Entity):
    """An account on an exchange. Only the NAMES of its credentials are carried, never the values."""
    BOOLS = (BAFieldConstants.IS_DEMO, BAFieldConstants.ENABLED)
    id: int
    user_id: int
    exchange_id: int
    label: str
    is_demo: bool
    enabled: bool
    user: str
    exchange: str
    credential_keys: list = field(default_factory=list)
