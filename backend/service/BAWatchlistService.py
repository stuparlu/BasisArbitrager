from ..repository.BAWatchlistRepository import BAWatchlistRepository as repo
from .BAValidationService import BAValidationService as v
from ..common.constants.BAFieldConstants import BAFieldConstants


def list_watchlist(user_id=None): return repo.list_all(user_id)


def add_watch(user_id, pair_id, exchange_ids, min_gap_bps=0.0): return repo.add(user_id, pair_id, v.exchange_ids(exchange_ids), float(min_gap_bps))


def patch_watch(wid, exchange_ids=None, min_gap_bps=None, enabled=None):
    return repo.update(wid, v.exchange_ids(exchange_ids) if exchange_ids is not None else None, float(min_gap_bps) if min_gap_bps is not None else None, enabled)


def delete_watch(wid): repo.delete(wid); return {BAFieldConstants.DELETED: wid}
