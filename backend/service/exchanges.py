from dataclasses import replace

from ..engine import exchanges as adapters, feeds
from ..repository import exchanges as repo
from . import validation as v
from ..strings import T
from ..util.errors import BadRequest, NotFound


def _flag(e):
    a = adapters.get(e.name); st = feeds.status()["exchanges"].get(e.name, {})
    return replace(e, fetcher=a is not None, capabilities=a.capabilities if a else [], streamable=bool(a and a.streamable), stream_reason=st.get("reason", ""),
                   stream_state=st.get("state", "unsupported" if not (a and a.streamable) else "off"))


def list_exchanges(): return [_flag(e) for e in repo.list_all()]


def _kind_chain(kind, chain):
    """(kind, chain) as stored: a dex names its chain, a cex has none."""
    kind = v.kind(kind)
    if kind == "dex":
        if not chain: raise BadRequest(T.errors.exchanges.chainRequired)
        return kind, v.chain(chain)
    if chain: raise BadRequest(T.errors.exchanges.chainOnlyDex)
    return kind, None


def _check_chain(name, chain):
    """An adapter that knows which chains it can quote refuses an exchange row on any other."""
    a = adapters.get(name)
    if chain and a and getattr(a, "chains", None) and chain not in a.chains: raise BadRequest(T.errors.exchanges.chainUnsupported, name=name, chain=chain, chains=', '.join(a.chains))


def add_exchange(name, kind, api_base, chain=None):
    name = (name or "").strip().lower()
    if not name or len(name) > 32 or not name.replace("-", "").replace("_", "").isalnum(): raise BadRequest(T.errors.exchanges.badName)
    kind, chain = _kind_chain(kind, chain); _check_chain(name, chain)
    return _flag(repo.add(name, kind, v.url(api_base), chain))


def patch_exchange(eid, enabled=None, api_base=None, kind=None, stream_enabled=None, chain=None):
    if stream_enabled:
        e = repo.get(eid)
        if not e: raise NotFound(T.errors.exchanges.notFound, id=eid)
        a = adapters.get(e.name)
        if not (a and a.streamable): raise BadRequest(T.errors.exchanges.noStream, name=e.name)
    if kind is not None: kind, chain = _kind_chain(kind, chain)
    elif chain is not None: chain = v.chain(chain)
    if chain:
        e = repo.get(eid)
        if e: _check_chain(e.name, chain)
    return _flag(repo.update(eid, enabled, v.url(api_base) if api_base is not None else None, kind, stream_enabled, chain))


def delete_exchange(eid): repo.delete(eid); return {"deleted": eid}
