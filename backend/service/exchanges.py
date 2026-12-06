from dataclasses import replace

from ..engine import exchanges as adapters, feeds
from ..repository import exchanges as repo
from . import validation as v


def _flag(e):
    a = adapters.get(e.name); st = feeds.status()["exchanges"].get(e.name, {})
    return replace(e, fetcher=a is not None, streamable=bool(a and a.streamable), stream_reason=st.get("reason", ""),
                   stream_state=st.get("state", "unsupported" if not (a and a.streamable) else "off"))


def list_exchanges(): return [_flag(e) for e in repo.list_all()]


def add_exchange(name, kind, api_base):
    name = (name or "").strip().lower()
    if not name or len(name) > 32 or not name.replace("-", "").replace("_", "").isalnum(): raise ValueError("name must be 1-32 chars: a-z, 0-9, '-' or '_'")
    return _flag(repo.add(name, v.kind(kind), v.url(api_base)))


def patch_exchange(eid, enabled=None, api_base=None, kind=None, stream_enabled=None):
    if stream_enabled:
        e = repo.get(eid)
        if not e: raise LookupError(f"exchange {eid} not found")
        a = adapters.get(e.name)
        if not (a and a.streamable): raise ValueError(f"exchange '{e.name}' has no websocket feed (no adapter that streams)")
    return _flag(repo.update(eid, enabled, v.url(api_base) if api_base is not None else None, v.kind(kind) if kind is not None else None, stream_enabled))


def delete_exchange(eid): repo.delete(eid); return {"deleted": eid}
