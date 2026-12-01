from ..engine import exchanges as adapters
from ..entity import MARKET_TYPES
from ..repository import settings
from ..repository import exchanges as exchange_repo, pairs as repo
from . import validation as v


def list_pairs(): return repo.list_all()


def _check_market(m, quote):
    """Validate a market dict {exchange_id, market_type, market_symbol, fee_taker_bps?} against its exchange (a live call) and return it with the fee filled in."""
    if m["market_type"] not in MARKET_TYPES: raise ValueError(f"market_type must be one of {MARKET_TYPES}")
    ex = exchange_repo.get(m["exchange_id"])
    if not ex: raise LookupError(f"exchange {m['exchange_id']} not found")
    if not ex.enabled: raise ValueError(f"exchange '{ex.name}' is disabled")
    adapter = adapters.get(ex.name)
    if not adapter: raise ValueError(f"no fetcher/validator for exchange '{ex.name}' yet - add an adapter in backend/engine/exchanges/")
    symbol = v.text(m["market_symbol"], "market_symbol", 100)
    try: adapter.validate(ex, m["market_type"], symbol, quote)
    except (ValueError, LookupError): raise
    except Exception as e: raise RuntimeError(f"could not validate {ex.name} {symbol}: {type(e).__name__}: {e}")
    fee = m.get("fee_taker_bps")
    return dict(m, market_symbol=symbol, fee_taker_bps=settings.value(f"fee.default_{m['market_type']}_bps") if fee is None else float(fee))


def add_pair(base, quote, markets=()):
    """All-or-nothing: every market is validated against its exchange before anything is saved."""
    base, quote = v.text(base, "base", 20).upper(), v.text(quote, "quote", 20).upper()
    if base == quote: raise ValueError("base and quote must differ")
    return repo.add(base, quote, [_check_market(m, quote) for m in markets])


def delete_pair(pid): repo.delete(pid); return {"deleted": pid}


def add_market(pid, m):
    p = repo.get(pid)
    if not p: raise LookupError(f"pair {pid} not found")
    return repo.add_market(pid, _check_market(m, p.quote_symbol))


def patch_market(mid, fee_taker_bps=None, enabled=None, market_symbol=None):
    return repo.update_market(mid, float(fee_taker_bps) if fee_taker_bps is not None else None, enabled,
                              v.text(market_symbol, "market_symbol", 100) if market_symbol is not None else None)


def delete_market(mid): return repo.delete_market(mid)
