"""Admin-tweakable settings: the registry (entity.setting) + the stored overrides (repository.settings)."""
from ..entity import BY_KEY, SETTINGS
from ..repository import BASettingsRepository as repo
from ..common.constants.BACommonConstants import BACommonConstants
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BABadRequestError, BANotFoundError


def list_settings():
    over = repo.overridden()
    return [dict(key=s.key, group=s.group, label=s.label, help=s.help, type=s.type, unit=s.unit, min=s.min, max=s.max, choices=list(s.choices), default=s.public(s.default),
                 value=s.public(over.get(s.key, s.default)), is_default=s.key not in over) for s in SETTINGS]


def update(values):
    """values: {key: value}. Everything is validated first; nothing is written when one entry is bad."""
    if not isinstance(values, dict) or not values: raise BABadRequestError(BAErrorsConstants.errors.settings.valuesShape, shape=BACommonConstants.common.shape.keyValue)
    unknown = [k for k in values if k not in BY_KEY]
    if unknown: raise BANotFoundError(BAErrorsConstants.errors.settings.unknownSetting, key=unknown[0])
    repo.set_many({k: BY_KEY[k].parse(v) for k, v in values.items()})
    return list_settings()


def reset(key):
    if key not in BY_KEY: raise BANotFoundError(BAErrorsConstants.errors.settings.unknownSetting, key=key)
    repo.reset(key); return list_settings()
