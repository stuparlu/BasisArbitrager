"""Tokens a DEX trades. A token is added by address: the adapter of a DEX on that chain says whether the address is real and fills symbol and decimals."""
from ..engine import exchanges as adapters
from ..repository.BAExchangesRepository import BAExchangesRepository as exchange_repo
from ..repository.BATokensRepository import BATokensRepository as repo
from .BAValidationService import BAValidationService as v
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BABadRequestError, BAUpstreamError
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.constants.BAVocabularyConstants import BAVocabularyConstants


def list_tokens(): return repo.list_all()


def add_token(chain, address, exchange_id=None):
    """The address is looked up at ONE exchange and nowhere else (an adapter only ever talks to its own venue): the one named by `exchange_id`, or the only enabled
    DEX of the chain. With several DEXes on the chain the caller must say which."""
    chain, address = v.chain(chain), v.text(address, BAErrorsConstants.errors.common.what.address, 100)
    dexes = [e for e in exchange_repo.list_all() if e.kind == BAVocabularyConstants.DEX and e.chain == chain and e.enabled and adapters.get(e.name)]
    if exchange_id is not None:
        ex = next((e for e in dexes if e.id == exchange_id), None)
        if not ex: raise BABadRequestError(BAErrorsConstants.errors.tokens.exchangeNotDex, id=exchange_id, chain=chain)
    elif len(dexes) == 1: ex = dexes[0]
    elif not dexes: raise BABadRequestError(BAErrorsConstants.errors.tokens.noDex, chain=chain)
    else: raise BABadRequestError(BAErrorsConstants.errors.tokens.severalDexes, chain=chain, names=BAPatternConstants.COMMA_SPACE.join(e.name for e in dexes))
    a = adapters.get(ex.name)
    if not a.valid_address(address): raise BABadRequestError(BAErrorsConstants.errors.tokens.badAddress, address=address, chain=chain)
    address = a.normalize_address(address)
    try: symbol, decimals = a.describe_token(ex.api_base, address, chain)
    except (ValueError, LookupError): raise
    except Exception as e: raise BAUpstreamError(BAErrorsConstants.errors.tokens.lookupFailed, name=ex.name, type=type(e).__name__, message=str(e))
    return repo.add(chain, address, symbol, decimals)


def patch_token(tid, enabled=None):
    if enabled is None: raise BABadRequestError(BAErrorsConstants.errors.tokens.nothingToChange)
    return repo.set_enabled(tid, enabled)


def delete_token(tid): repo.delete(tid); return {BAFieldConstants.DELETED: tid}
