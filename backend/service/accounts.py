from ..engine import exchanges as adapters
from ..repository import accounts as repo
from . import validation as v
from ..strings import T
from ..util.errors import BadRequest, NotFound


def list_accounts(user_id=None): return repo.list_all(user_id)


def add_account(user_id, exchange_id, label, is_demo=False): return repo.add(user_id, exchange_id, v.text(label, T.errors.common.what.label, 40), is_demo)


def patch_account(aid, label=None, is_demo=None, enabled=None):
    return repo.update(aid, v.text(label, T.errors.common.what.label, 40) if label is not None else None, is_demo, enabled)


def delete_account(aid): repo.delete(aid); return {"deleted": aid}


def set_credentials(account_id, creds):
    """creds: {credential_key: value}. Upserts one row per key; keys not mentioned are kept."""
    if not creds: raise BadRequest(T.errors.accounts.noCredentials)
    clean = {}
    for k, val in creds.items():
        k, val = v.text(k, T.errors.common.what.credentialKey, 64), (val or "").strip()
        if not val: raise BadRequest(T.errors.accounts.emptyValue, key=k)
        clean[k] = val
    return repo.set_credentials(account_id, clean)


def delete_credential(account_id, key): return repo.delete_credential(account_id, key)


def test_connection(account_id):
    """Read-only connection check through the account's exchange adapter."""
    a = repo.get_credentials(account_id)
    if not a: raise NotFound(T.errors.accounts.notFound)
    adapter = adapters.get(a["exchange"])
    ok, detail = adapter.check_account(a["credentials"], a["is_demo"]) if adapter else (False, T.accountCheck.noTest.fill(name=a['exchange']))
    return {"ok": ok, "detail": detail}
