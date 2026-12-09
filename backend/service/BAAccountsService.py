from ..engine import exchanges as adapters
from ..repository.BAAccountsRepository import BAAccountsRepository as repo
from .BAValidationService import BAValidationService as v
from ..common.constants.BAAccountCheckConstants import BAAccountCheckConstants
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BABadRequestError, BANotFoundError
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAPatternConstants import BAPatternConstants


def list_accounts(user_id=None): return repo.list_all(user_id)


def add_account(user_id, exchange_id, label, is_demo=False): return repo.add(user_id, exchange_id, v.text(label, BAErrorsConstants.errors.common.what.label, 40), is_demo)


def patch_account(aid, label=None, is_demo=None, enabled=None):
    return repo.update(aid, v.text(label, BAErrorsConstants.errors.common.what.label, 40) if label is not None else None, is_demo, enabled)


def delete_account(aid): repo.delete(aid); return {BAFieldConstants.DELETED: aid}


def set_credentials(account_id, creds):
    """creds: {credential_key: value}. Upserts one row per key; keys not mentioned are kept."""
    if not creds: raise BABadRequestError(BAErrorsConstants.errors.accounts.noCredentials)
    clean = {}
    for k, val in creds.items():
        k, val = v.text(k, BAErrorsConstants.errors.common.what.credentialKey, 64), (val or BAPatternConstants.EMPTY).strip()
        if not val: raise BABadRequestError(BAErrorsConstants.errors.accounts.emptyValue, key=k)
        clean[k] = val
    return repo.set_credentials(account_id, clean)


def delete_credential(account_id, key): return repo.delete_credential(account_id, key)


def test_connection(account_id):
    """Read-only connection check through the account's exchange adapter."""
    a = repo.get_credentials(account_id)
    if not a: raise BANotFoundError(BAErrorsConstants.errors.accounts.notFound)
    adapter = adapters.get(a[BAFieldConstants.EXCHANGE])
    ok, detail = adapter.check_account(a[BAFieldConstants.CREDENTIALS], a[BAFieldConstants.IS_DEMO]) if adapter else (False, BAAccountCheckConstants.accountCheck.noTest.fill(name=a[BAFieldConstants.EXCHANGE]))
    return {BAFieldConstants.OK: ok, BAFieldConstants.DETAIL: detail}
