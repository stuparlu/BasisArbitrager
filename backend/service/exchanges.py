from dataclasses import replace

from ..engine import exchanges as adapters
from ..repository import exchanges as repo
from . import validation as v


def _flag(e): return replace(e, fetcher=adapters.get(e.name) is not None)


def list_exchanges(): return [_flag(e) for e in repo.list_all()]


def add_exchange(name, kind, api_base):
    name = (name or "").strip().lower()
    if not name or len(name) > 32 or not name.replace("-", "").replace("_", "").isalnum(): raise ValueError("name must be 1-32 chars: a-z, 0-9, '-' or '_'")
    return _flag(repo.add(name, v.kind(kind), v.url(api_base)))


def patch_exchange(eid, enabled=None, api_base=None, kind=None):
    return _flag(repo.update(eid, enabled, v.url(api_base) if api_base is not None else None, v.kind(kind) if kind is not None else None))


def delete_exchange(eid): repo.delete(eid); return {"deleted": eid}
