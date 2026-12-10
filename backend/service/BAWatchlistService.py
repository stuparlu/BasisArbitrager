"""Cross-exchange opportunities: what the API returns is the engine object's `view()` (min_gap_bps, pair, exchange_ids)."""
from ..engine.opportunity.BAOpportunityLoader import get, load
from . import BAValidationService as v
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAVocabularyConstants import BAVocabularyConstants
from ..repository import BAWatchlistRepository as repo


def list_watchlist(user_id=None): return [o.view() for o in load(user_id, enabled_only=False, type=BAVocabularyConstants.CROSS)]


def get_watch(wid): return get(wid)


def add_watch(user_id, pair_id, exchange_ids, min_gap_bps=0.0):
    return get(repo.add(user_id, pair_id, v.exchange_ids(exchange_ids), float(min_gap_bps))[BAFieldConstants.ID]).view()


def patch_watch(wid, exchange_ids=None, min_gap_bps=None, enabled=None):
    repo.update(wid, v.exchange_ids(exchange_ids) if exchange_ids is not None else None, float(min_gap_bps) if min_gap_bps is not None else None, enabled)
    return get(wid).view()


def delete_watch(wid): repo.delete(wid); return {BAFieldConstants.DELETED: wid}
