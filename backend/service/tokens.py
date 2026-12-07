"""Tokens a DEX trades. A token is added by address: the adapter of a DEX on that chain says whether the address is real and fills symbol and decimals."""
from ..engine import exchanges as adapters
from ..repository import exchanges as exchange_repo, tokens as repo
from . import validation as v


def list_tokens(): return repo.list_all()


def add_token(chain, address, exchange_id=None):
    """The address is looked up at ONE exchange and nowhere else (an adapter only ever talks to its own venue): the one named by `exchange_id`, or the only enabled
    DEX of the chain. With several DEXes on the chain the caller must say which."""
    chain, address = v.chain(chain), v.text(address, "address", 100)
    dexes = [e for e in exchange_repo.list_all() if e.kind == "dex" and e.chain == chain and e.enabled and adapters.get(e.name)]
    if exchange_id is not None:
        ex = next((e for e in dexes if e.id == exchange_id), None)
        if not ex: raise ValueError(f"exchange {exchange_id} is not an enabled DEX with an adapter on chain '{chain}'")
    elif len(dexes) == 1: ex = dexes[0]
    elif not dexes: raise ValueError(f"no enabled DEX with an adapter on chain '{chain}': add one on Admin > Exchanges first")
    else: raise ValueError(f"several DEXes are on chain '{chain}' ({', '.join(e.name for e in dexes)}): say which one looks the token up")
    a = adapters.get(ex.name)
    if not a.valid_address(address): raise ValueError(f"'{address}' is not a valid token address on {chain}")
    address = a.normalize_address(address)
    try: symbol, decimals = a.describe_token(ex.api_base, address, chain)
    except (ValueError, LookupError): raise
    except Exception as e: raise RuntimeError(f"could not look up the token at {ex.name}: {type(e).__name__}: {e}")
    return repo.add(chain, address, symbol, decimals)


def patch_token(tid, enabled=None):
    if enabled is None: raise ValueError("nothing to change")
    return repo.set_enabled(tid, enabled)


def delete_token(tid): repo.delete(tid); return {"deleted": tid}
