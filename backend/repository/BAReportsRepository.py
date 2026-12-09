"""Saved arbitrage reports (tables reports, report_pairs, report_routes, report_windows). A report is written once, in one transaction."""
from ..database import tx
from .BARepositoryUtil import need, now
from ..common.constants.BADatabaseConstants import BADatabaseConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BASqlConstants import BASqlConstants

_PAIR_COLS = BAFieldConstants.ID_PAIR_ID_PAIR_SAMPLES_HITS_MAX_NET_BPS_AVG_NET_BPS_FIRST_SEEN_LAST_SEEN_AVAILABLE_S_LONGEST_S_WINDOWS_BEST_ROUTE


def list_all(user_id):
    with tx() as c:
        return [dict(r) for r in c.execute(BASqlConstants.SELECT_REPORTS_WITH_COUNT, (user_id, user_id))]


def get(rid):
    """Report with its pairs, each pair with its routes and windows; None when missing."""
    with tx() as c:
        r = c.execute(BASqlConstants.SELECT_REPORTS_BY_ID, (rid,)).fetchone()
        if not r: return None
        pairs = [dict(p) for p in c.execute(f"{BASqlConstants.SELECT_FRAGMENT}{_PAIR_COLS}{BASqlConstants.FROM_REPORT_PAIRS}", (rid,))]
        for p in pairs:
            p[BAFieldConstants.ROUTES] = [dict(x) for x in c.execute(BASqlConstants.SELECT_REPORT_ROUTES, (p[BAFieldConstants.ID],))]
            p[BAFieldConstants.WINDOW_LIST] = [dict(x) for x in c.execute(BASqlConstants.SELECT_REPORT_WINDOWS_BY_PAIR, (p[BAFieldConstants.ID],))]
        return dict(r) | {BADatabaseConstants.TABLE_PAIRS: pairs}


def save(user_id, name, period_from, period_to, min_net_bps, pairs_checked, samples, pairs):
    """pairs: [{pair_id, pair, samples, hits, max_net_bps, avg_net_bps, first_seen, last_seen, available_s, longest_s, windows, best_route,
    routes: [...], window_list: [...]}]. Everything or nothing."""
    with tx() as c:
        need(c, BADatabaseConstants.TABLE_USERS, user_id)
        rid = c.execute(BASqlConstants.INSERT_REPORTS,
                        (user_id, name, period_from, period_to, min_net_bps, pairs_checked, samples, now())).lastrowid
        for p in pairs:
            pid = c.execute(BASqlConstants.INSERT_REPORT_PAIRS,
                            (rid, p[BAFieldConstants.PAIR_ID], p[BAFieldConstants.PAIR], p[BAFieldConstants.SAMPLES], p[BAFieldConstants.HITS], p[BAFieldConstants.MAX_NET_BPS], p[BAFieldConstants.AVG_NET_BPS], p[BAFieldConstants.FIRST_SEEN], p[BAFieldConstants.LAST_SEEN], p[BAFieldConstants.AVAILABLE_S], p[BAFieldConstants.LONGEST_S], p[BAFieldConstants.WINDOWS], p[BAFieldConstants.BEST_ROUTE])).lastrowid
            for x in p[BAFieldConstants.ROUTES]:
                c.execute(BASqlConstants.INSERT_REPORT_ROUTES,
                          (pid, x[BAFieldConstants.BUY_LABEL], x[BAFieldConstants.SELL_LABEL], x[BAFieldConstants.BUY_FEE_BPS], x[BAFieldConstants.SELL_FEE_BPS], x[BAFieldConstants.HITS], x[BAFieldConstants.MAX_NET_BPS], x[BAFieldConstants.AVG_NET_BPS], x[BAFieldConstants.FIRST_SEEN], x[BAFieldConstants.LAST_SEEN], x[BAFieldConstants.AVAILABLE_S], x[BAFieldConstants.LONGEST_S]))
            for w in p[BAFieldConstants.WINDOW_LIST]:
                c.execute(BASqlConstants.INSERT_REPORT_WINDOWS,
                          (pid, w[BAFieldConstants.START_TS], w[BAFieldConstants.END_TS], w[BAFieldConstants.DURATION_S], w[BAFieldConstants.MAX_NET_BPS], w[BAFieldConstants.BEST_ROUTE]))
    return rid


def delete(rid):
    with tx() as c: need(c, BADatabaseConstants.TABLE_REPORTS, rid); c.execute(BASqlConstants.DELETE_REPORTS_BY_ID, (rid,))
