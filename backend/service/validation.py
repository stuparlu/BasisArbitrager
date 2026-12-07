"""Input checks shared by the services. Raise ValueError (the app turns it into HTTP 400)."""
import re


def text(v, what, maxlen=64):
    v = (v or "").strip()
    if not v: raise ValueError(f"{what} is required")
    if len(v) > maxlen: raise ValueError(f"{what} is too long")
    return v


def url(v):
    v = text(v, "api_base", 200).rstrip("/")
    if not v.startswith(("http://", "https://")): raise ValueError("api_base must start with http:// or https://")
    return v


def chain(v):
    v = (v or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9_-]{2,20}", v): raise ValueError("chain must be 2-20 chars: a-z, 0-9, '-' or '_' (solana, ethereum, ...)")
    return v


def kind(v):
    if v not in ("cex", "dex"): raise ValueError("kind must be 'cex' or 'dex'")
    return v


def exchange_ids(v):
    if not isinstance(v, list) or not v or not all(isinstance(i, int) and not isinstance(i, bool) for i in v): raise ValueError("exchange_ids must be a non-empty list of exchange ids")
    return sorted(set(v))
