from ..engine import exchanges as adapters
from ..entity import MARKET_TYPES
from ..repository.BASettingsRepository import BASettingsRepository as settings
from ..repository.BAExchangesRepository import BAExchangesRepository as exchange_repo
from ..repository.BAPairsRepository import BAPairsRepository as repo
from ..repository.BATokensRepository import BATokensRepository as token_repo
from .BAValidationService import BAValidationService as v
from ..common.constants.BAErrorsConstants import BAErrorsConstants
from ..common.constants.BASettingKeyConstants import BASettingKeyConstants

from ..common.dependencies.errors import BABadRequestError, BANotFoundError, BAUpstreamError
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAVocabularyConstants import BAVocabularyConstants


def list_pairs(): return repo.list_all()


def _check_market(m, quote):
    """Validate a market dict {exchange_id, market_type, market_symbol, fee_taker_bps?} against its exchange (a live call) and return it with the fee filled in."""
    if m[BAFieldConstants.MARKET_TYPE] not in MARKET_TYPES: raise BABadRequestError(BAErrorsConstants.errors.pairs.marketType, types=MARKET_TYPES)
    ex = exchange_repo.get(m[BAFieldConstants.EXCHANGE_ID])
    if not ex: raise BANotFoundError(BAErrorsConstants.errors.exchanges.notFound, id=m[BAFieldConstants.EXCHANGE_ID])
    if not ex.enabled: raise BABadRequestError(BAErrorsConstants.errors.pairs.exchangeDisabled, name=ex.name)
    adapter = adapters.get(ex.name)
    if not adapter: raise BABadRequestError(BAErrorsConstants.errors.pairs.noAdapter, name=ex.name)
    if m[BAFieldConstants.MARKET_TYPE] == BAVocabularyConstants.DEX:
        symbol, tokens = None, _tokens(m, ex)
    else:
        if m.get(BAFieldConstants.BASE_TOKEN_ID) or m.get(BAFieldConstants.QUOTE_TOKEN_ID): raise BABadRequestError(BAErrorsConstants.errors.pairs.tokensDexOnly)
        symbol, tokens = v.text(m.get(BAFieldConstants.MARKET_SYMBOL), BAErrorsConstants.errors.common.what.marketSymbol, 100), None
    try: adapter.validate(ex, m[BAFieldConstants.MARKET_TYPE], symbol, quote, tokens)
    except (ValueError, LookupError): raise
    except Exception as e: raise BAUpstreamError(BAErrorsConstants.errors.pairs.validateFailed, name=ex.name, market=symbol or BAErrorsConstants.errors.common.what.dexMarket, type=type(e).__name__, message=str(e))
    fee = m.get(BAFieldConstants.FEE_TAKER_BPS)
    return dict(m, market_symbol=symbol, fee_taker_bps=settings.value(BASettingKeyConstants.FEE_DEFAULT_BPS.format(market_type=m[BAFieldConstants.MARKET_TYPE])) if fee is None else float(fee))


def _tokens(m, ex):
    """(base token, quote token) of a dex market: both must exist, be enabled and live on the chain of the exchange. That they are the pair's assets is the user's business."""
    if m.get(BAFieldConstants.MARKET_SYMBOL): raise BABadRequestError(BAErrorsConstants.errors.pairs.dexNoSymbol)
    if not ex.chain: raise BABadRequestError(BAErrorsConstants.errors.pairs.notDex, name=ex.name)
    out = []
    for key in (BAFieldConstants.BASE_TOKEN_ID, BAFieldConstants.QUOTE_TOKEN_ID):
        if m.get(key) is None: raise BABadRequestError(BAErrorsConstants.errors.pairs.tokenRequired, key=key)
        t = token_repo.get(m[key])
        if not t: raise BANotFoundError(BAErrorsConstants.errors.tokens.notFound, id=m[key])
        if not t.enabled: raise BABadRequestError(BAErrorsConstants.errors.pairs.tokenDisabled, symbol=t.symbol)
        if t.chain != ex.chain: raise BABadRequestError(BAErrorsConstants.errors.pairs.tokenChain, symbol=t.symbol, chain=t.chain, name=ex.name, exchangeChain=ex.chain)
        out.append(t)
    if out[0].id == out[1].id: raise BABadRequestError(BAErrorsConstants.errors.pairs.sameTokens)
    return tuple(out)


def add_pair(base, quote, markets=()):
    """All-or-nothing: every market is validated against its exchange before anything is saved."""
    base, quote = v.text(base, BAErrorsConstants.errors.common.what.base, 20).upper(), v.text(quote, BAErrorsConstants.errors.common.what.quote, 20).upper()
    if base == quote: raise BABadRequestError(BAErrorsConstants.errors.pairs.sameSymbols)
    return repo.add(base, quote, [_check_market(m, quote) for m in markets])


def delete_pair(pid): repo.delete(pid); return {BAFieldConstants.DELETED: pid}


def add_market(pid, m):
    p = repo.get(pid)
    if not p: raise BANotFoundError(BAErrorsConstants.errors.pairs.notFound, id=pid)
    return repo.add_market(pid, _check_market(m, p.quote_symbol))


def patch_market(mid, fee_taker_bps=None, enabled=None, market_symbol=None):
    return repo.update_market(mid, float(fee_taker_bps) if fee_taker_bps is not None else None, enabled,
                              v.text(market_symbol, BAErrorsConstants.errors.common.what.marketSymbol, 100) if market_symbol is not None else None)


def delete_market(mid): return repo.delete_market(mid)
