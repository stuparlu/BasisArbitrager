from ..engine import exchanges as adapters
from ..entity import MARKET_TYPES
from ..repository import settings
from ..repository import exchanges as exchange_repo, pairs as repo, tokens as token_repo
from . import validation as v
from ..strings import T
from ..util.errors import BadRequest, NotFound, Upstream


def list_pairs(): return repo.list_all()


def _check_market(m, quote):
    """Validate a market dict {exchange_id, market_type, market_symbol, fee_taker_bps?} against its exchange (a live call) and return it with the fee filled in."""
    if m["market_type"] not in MARKET_TYPES: raise BadRequest(T.errors.pairs.marketType, types=MARKET_TYPES)
    ex = exchange_repo.get(m["exchange_id"])
    if not ex: raise NotFound(T.errors.exchanges.notFound, id=m['exchange_id'])
    if not ex.enabled: raise BadRequest(T.errors.pairs.exchangeDisabled, name=ex.name)
    adapter = adapters.get(ex.name)
    if not adapter: raise BadRequest(T.errors.pairs.noAdapter, name=ex.name)
    if m["market_type"] == "dex":
        symbol, tokens = None, _tokens(m, ex)
    else:
        if m.get("base_token_id") or m.get("quote_token_id"): raise BadRequest(T.errors.pairs.tokensDexOnly)
        symbol, tokens = v.text(m.get("market_symbol"), T.errors.common.what.marketSymbol, 100), None
    try: adapter.validate(ex, m["market_type"], symbol, quote, tokens)
    except (ValueError, LookupError): raise
    except Exception as e: raise Upstream(T.errors.pairs.validateFailed, name=ex.name, market=symbol or T.errors.common.what.dexMarket, type=type(e).__name__, message=str(e))
    fee = m.get("fee_taker_bps")
    return dict(m, market_symbol=symbol, fee_taker_bps=settings.value(f"fee.default_{m['market_type']}_bps") if fee is None else float(fee))


def _tokens(m, ex):
    """(base token, quote token) of a dex market: both must exist, be enabled and live on the chain of the exchange. That they are the pair's assets is the user's business."""
    if m.get("market_symbol"): raise BadRequest(T.errors.pairs.dexNoSymbol)
    if not ex.chain: raise BadRequest(T.errors.pairs.notDex, name=ex.name)
    out = []
    for key in ("base_token_id", "quote_token_id"):
        if m.get(key) is None: raise BadRequest(T.errors.pairs.tokenRequired, key=key)
        t = token_repo.get(m[key])
        if not t: raise NotFound(T.errors.tokens.notFound, id=m[key])
        if not t.enabled: raise BadRequest(T.errors.pairs.tokenDisabled, symbol=t.symbol)
        if t.chain != ex.chain: raise BadRequest(T.errors.pairs.tokenChain, symbol=t.symbol, chain=t.chain, name=ex.name, exchangeChain=ex.chain)
        out.append(t)
    if out[0].id == out[1].id: raise BadRequest(T.errors.pairs.sameTokens)
    return tuple(out)


def add_pair(base, quote, markets=()):
    """All-or-nothing: every market is validated against its exchange before anything is saved."""
    base, quote = v.text(base, T.errors.common.what.base, 20).upper(), v.text(quote, T.errors.common.what.quote, 20).upper()
    if base == quote: raise BadRequest(T.errors.pairs.sameSymbols)
    return repo.add(base, quote, [_check_market(m, quote) for m in markets])


def delete_pair(pid): repo.delete(pid); return {"deleted": pid}


def add_market(pid, m):
    p = repo.get(pid)
    if not p: raise NotFound(T.errors.pairs.notFound, id=pid)
    return repo.add_market(pid, _check_market(m, p.quote_symbol))


def patch_market(mid, fee_taker_bps=None, enabled=None, market_symbol=None):
    return repo.update_market(mid, float(fee_taker_bps) if fee_taker_bps is not None else None, enabled,
                              v.text(market_symbol, T.errors.common.what.marketSymbol, 100) if market_symbol is not None else None)


def delete_market(mid): return repo.delete_market(mid)
