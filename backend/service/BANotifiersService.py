"""Notifiers: the business rules between the repository and the HTTP layer. Validates a notifier against its service's
handler, masks the secret config values in everything that leaves this module, merges a config save, and owns the user's
own entries (one address per entry, several entries allowed)."""
from ..engine import notifier as handlers
from ..repository import BANotifiersRepository as repo
from . import BAValidationService as v
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BABadRequestError, BANotFoundError
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAPatternConstants import BAPatternConstants


def _found(nid):
    n = repo.get(nid)
    if not n: raise BANotFoundError(BAErrorsConstants.errors.common.notFound, what=BAErrorsConstants.errors.common.what.notifier, id=nid)
    return n


def _handler(n):
    h = handlers.get(n.service)
    if not h: raise BABadRequestError(BAErrorsConstants.errors.notifiers.unknownService, service=n.service)
    return h


def _view(n):
    """The admin's notifier dict: the secret config values are never in it, only the NAMES of the ones that are set."""
    h = handlers.get(n.service)
    secrets = h.secrets if h else ()
    return {BAFieldConstants.ID: n.id, BAFieldConstants.NAME: n.name, BAFieldConstants.SERVICE: n.service, BAFieldConstants.ENABLED: n.enabled,
            BAFieldConstants.CREATED_AT: n.created_at, BAFieldConstants.USERS_COUNT: n.users_count,
            BAFieldConstants.CONFIG: {k: val for k, val in n.config.items() if k not in secrets},
            BAFieldConstants.SECRETS_SET: [k for k in secrets if n.config.get(k)]}


def _fields(handler, config):
    """The given config values trimmed; a key the service does not have is refused. Empty values are kept as ''."""
    out = {}
    for k, val in (config or {}).items():
        if k not in handler.fields: raise BABadRequestError(BAErrorsConstants.errors.notifiers.unknownField, service=handler.service, field=k)
        out[k] = (val or BAPatternConstants.EMPTY).strip()
    return out


def _require(handler, config):
    missing = [f for f in handler.required if not config.get(f)]
    if missing: raise BABadRequestError(BAErrorsConstants.errors.notifiers.missingField, field=missing[0], service=handler.service)


def services():
    """One descriptor per registered handler (the add form builds its inputs from it)."""
    return [{BAFieldConstants.SERVICE: h.service, BAFieldConstants.FIELDS: list(h.fields), BAFieldConstants.SECRETS: list(h.secrets),
             BAFieldConstants.CHOICES: {k: list(vals) for k, vals in h.choices.items()}, BAFieldConstants.REQUIRED: list(h.required)} for h in handlers.HANDLERS.values()]


def list_notifiers(): return [_view(n) for n in repo.list_all()]


def add_notifier(name, service, config):
    name = v.text(name, BAErrorsConstants.errors.common.what.notifier, 64)
    h = handlers.get(service)
    if not h: raise BABadRequestError(BAErrorsConstants.errors.notifiers.unknownService, service=service)
    clean = {k: val for k, val in _fields(h, config).items() if val}                 # empty values are dropped on add
    _require(h, clean)
    return _view(repo.add(name, service, clean))


def patch_notifier(nid, name=None, enabled=None):
    return _view(repo.update(nid, v.text(name, BAErrorsConstants.errors.common.what.notifier, 64) if name is not None else None, enabled))


def set_config(nid, config):
    """Merges a config save: a secret sent empty keeps the stored value, the required fields are checked on the merged result."""
    n = _found(nid); h = _handler(n)
    given = _fields(h, config)
    upsert = {k: val for k, val in given.items() if val or k not in h.secrets}
    _require(h, {**n.config, **upsert})
    return _view(repo.set_config(nid, upsert))


def delete_notifier(nid): repo.delete(nid); return {BAFieldConstants.DELETED: nid}


def test_notifier(nid):
    n = _found(nid); h = handlers.get(n.service)
    ok, detail = h.check(n) if h else (False, BAErrorsConstants.errors.notifiers.unknownService.fill(service=n.service))
    return {BAFieldConstants.OK: ok, BAFieldConstants.DETAIL: detail}


def mine(user_id):
    """The user's own settings: the ENABLED notifiers (id, name, service) and the user's entries for those only. No config."""
    enabled = {n.id: n for n in repo.list_all() if n.enabled}
    return {BAFieldConstants.NOTIFIERS: [{BAFieldConstants.ID: n.id, BAFieldConstants.NAME: n.name, BAFieldConstants.SERVICE: n.service} for n in enabled.values()],
            BAFieldConstants.ENTRIES: [{BAFieldConstants.ID: e.id, BAFieldConstants.NOTIFIER_ID: e.notifier_id, BAFieldConstants.ADDRESS: e.address} for e in repo.entries(user_id) if e.notifier_id in enabled]}


def add_entry(user_id, notifier_id, address):
    n = _found(notifier_id); h = _handler(n)
    e = repo.add_entry(user_id, notifier_id, h.clean_address(address))
    return {BAFieldConstants.ID: e.id, BAFieldConstants.NOTIFIER_ID: e.notifier_id, BAFieldConstants.ADDRESS: e.address}


def delete_entry(user_id, eid): repo.delete_entry(user_id, eid); return {BAFieldConstants.DELETED: eid}
