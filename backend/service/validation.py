"""Input checks shared by the services. Raise ValueError (the app turns it into HTTP 400)."""
import re

from ..strings import T
from ..util.errors import BadRequest


def text(v, what, maxlen=64):
    v = (v or "").strip()
    if not v: raise BadRequest(T.errors.validation.required, what=what)
    if len(v) > maxlen: raise BadRequest(T.errors.validation.tooLong, what=what)
    return v


def url(v):
    v = text(v, T.errors.common.what.apiBase, 200).rstrip("/")
    if not v.startswith(("http://", "https://")): raise BadRequest(T.errors.validation.apiBase)
    return v


def chain(v):
    v = (v or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9_-]{2,20}", v): raise BadRequest(T.errors.validation.chain)
    return v


def kind(v):
    if v not in ("cex", "dex"): raise BadRequest(T.errors.validation.kind)
    return v


def exchange_ids(v):
    if not isinstance(v, list) or not v or not all(isinstance(i, int) and not isinstance(i, bool) for i in v): raise BadRequest(T.errors.validation.exchangeIds)
    return sorted(set(v))
