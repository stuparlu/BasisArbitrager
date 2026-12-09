from ..database import IntegrityError, tx
from ..entity import Exchange
from .BARepositoryUtil import need, now, readable
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BABadRequestError
from ..common.constants.BADatabaseConstants import BADatabaseConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BASqlConstants import BASqlConstants

_SQL = BASqlConstants.SELECT_EXCHANGES_WITH_COUNTS


def list_all():
    with tx() as c: return [Exchange.from_row(r) for r in c.execute(_SQL + BASqlConstants.ORDER)]


def get(eid):
    with tx() as c:
        r = c.execute(_SQL + BASqlConstants.WHERE_4, (eid,)).fetchone()
        return Exchange.from_row(r) if r else None


def add(name, kind, api_base, chain=None):
    with tx() as c:
        try: i = c.execute(BASqlConstants.INSERT_EXCHANGES, (name, kind, api_base, chain, now())).lastrowid
        except IntegrityError as e:
            if getattr(e, BAFieldConstants.SQLSTATE, None) == BADatabaseConstants.SQLSTATE_UNIQUE: raise BABadRequestError(BAErrorsConstants.errors.exchanges.exists, name=name)
            raise readable(e)
    return get(i)


def update(eid, enabled=None, api_base=None, kind=None, stream_enabled=None, chain=None):
    """`kind` and `chain` go together (the schema wants a chain exactly for a dex): pass chain=None with kind='cex' to clear it."""
    with tx() as c:
        need(c, BADatabaseConstants.TABLE_EXCHANGES, eid)
        if kind is not None or chain is not None:
            try: c.execute(BASqlConstants.UPDATE_EXCHANGES_BY_ID_COALESCE, (kind, chain, eid))
            except IntegrityError as e: raise readable(e)
        if enabled is not None: c.execute(BASqlConstants.UPDATE_EXCHANGES_BY_ID_2, (int(bool(enabled)), eid))
        if api_base is not None: c.execute(BASqlConstants.UPDATE_EXCHANGES_BY_ID, (api_base, eid))
        if stream_enabled is not None: c.execute(BASqlConstants.UPDATE_EXCHANGES_BY_ID_3, (int(bool(stream_enabled)), eid))
    return get(eid)


def delete(eid):
    with tx() as c: need(c, BADatabaseConstants.TABLE_EXCHANGES, eid); c.execute(BASqlConstants.DELETE_EXCHANGES_BY_ID, (eid,))
