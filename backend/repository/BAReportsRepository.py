"""Saved arbitrage reports (tables reports, report_pairs, report_routes, report_windows, report_triangles,
report_triangle_routes, report_triangle_windows). A report is written once, in one transaction."""
from ..database import tx
from .BARepositoryUtil import need, now
from ..common.constants.BADatabaseConstants import BADatabaseConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BASqlConstants import BASqlConstants

_PAIR_COLS = BAFieldConstants.ID_PAIR_ID_PAIR_SAMPLES_HITS_MAX_NET_BPS_AVG_NET_BPS_FIRST_SEEN_LAST_SEEN_AVAILABLE_S_LONGEST_S_WINDOWS_BEST_ROUTE
_TRIANGLE_LEGS = (BAFieldConstants.LEG_1, BAFieldConstants.LEG_2, BAFieldConstants.LEG_3)
_ROUTE_LEG_LABEL = (BAFieldConstants.LEG_1_LABEL, BAFieldConstants.LEG_2_LABEL, BAFieldConstants.LEG_3_LABEL)
_ROUTE_LEG_SIDE = (BAFieldConstants.LEG_1_SIDE, BAFieldConstants.LEG_2_SIDE, BAFieldConstants.LEG_3_SIDE)
_ROUTE_LEG_FEE = (BAFieldConstants.LEG_1_FEE_BPS, BAFieldConstants.LEG_2_FEE_BPS, BAFieldConstants.LEG_3_FEE_BPS)


def _triangle_route(x):
    """One route row -> its payload: the 3x3 leg columns become legs = [{label, side, fee_bps} x3]."""
    row = dict(x)
    row[BAFieldConstants.LEGS] = [dict(label=row.pop(label), side=row.pop(side), fee_bps=row.pop(fee))
                                  for label, side, fee in zip(_ROUTE_LEG_LABEL, _ROUTE_LEG_SIDE, _ROUTE_LEG_FEE)]
    return row


def list_all(user_id):
    with tx() as c:
        return [dict(r) for r in c.execute(BASqlConstants.SELECT_REPORTS_WITH_COUNT, (user_id, user_id))]


def get(rid):
    """Report with its pairs (each with routes and windows) and its triangles (each with routes and windows); None when missing."""
    with tx() as c:
        r = c.execute(BASqlConstants.SELECT_REPORTS_BY_ID, (rid,)).fetchone()
        if not r: return None
        pairs = [dict(p) for p in c.execute(f"{BASqlConstants.SELECT_FRAGMENT}{_PAIR_COLS}{BASqlConstants.FROM_REPORT_PAIRS}", (rid,))]
        for p in pairs:
            p[BAFieldConstants.ROUTES] = [dict(x) for x in c.execute(BASqlConstants.SELECT_REPORT_ROUTES, (p[BAFieldConstants.ID],))]
            p[BAFieldConstants.WINDOW_LIST] = [dict(x) for x in c.execute(BASqlConstants.SELECT_REPORT_WINDOWS_BY_PAIR, (p[BAFieldConstants.ID],))]
        triangles = []
        for row in c.execute(BASqlConstants.SELECT_REPORT_TRIANGLES, (rid,)):
            t = dict(row)
            t[BAFieldConstants.LEGS] = [t.pop(k) for k in _TRIANGLE_LEGS]
            t[BAFieldConstants.ROUTES] = [_triangle_route(x) for x in c.execute(BASqlConstants.SELECT_REPORT_TRIANGLE_ROUTES, (t[BAFieldConstants.ID],))]
            t[BAFieldConstants.WINDOW_LIST] = [dict(w) for w in c.execute(BASqlConstants.SELECT_REPORT_TRIANGLE_WINDOWS, (t[BAFieldConstants.ID],))]
            triangles.append(t)
        return dict(r) | {BADatabaseConstants.TABLE_PAIRS: pairs, BAFieldConstants.TRIANGLES: triangles}


def save(user_id, name, period_from, period_to, pairs_checked, triangles_checked, samples, pairs, triangles):
    """pairs: [{pair_id, pair, min_net_bps, samples, hits, max_net_bps, avg_net_bps, first_seen, last_seen, available_s,
    longest_s, windows, best_route, routes: [...], window_list: [...]}]; triangles: [{opportunity_id, exchange, legs,
    min_net_bps, samples, hits, ..., routes: [{path, legs: [{label, side, fee_bps} x3], ...}], window_list: [...]}].
    Everything or nothing."""
    with tx() as c:
        need(c, BADatabaseConstants.TABLE_USERS, user_id)
        rid = c.execute(BASqlConstants.INSERT_REPORTS,
                        (user_id, name, period_from, period_to, pairs_checked, triangles_checked, samples, now())).lastrowid
        for p in pairs:
            pid = c.execute(BASqlConstants.INSERT_REPORT_PAIRS,
                            (rid, p[BAFieldConstants.PAIR_ID], p[BAFieldConstants.PAIR], p[BAFieldConstants.MIN_NET_BPS], p[BAFieldConstants.SAMPLES], p[BAFieldConstants.HITS], p[BAFieldConstants.MAX_NET_BPS], p[BAFieldConstants.AVG_NET_BPS], p[BAFieldConstants.FIRST_SEEN], p[BAFieldConstants.LAST_SEEN], p[BAFieldConstants.AVAILABLE_S], p[BAFieldConstants.LONGEST_S], p[BAFieldConstants.WINDOWS], p[BAFieldConstants.BEST_ROUTE])).lastrowid
            for x in p[BAFieldConstants.ROUTES]:
                c.execute(BASqlConstants.INSERT_REPORT_ROUTES,
                          (pid, x[BAFieldConstants.BUY_LABEL], x[BAFieldConstants.SELL_LABEL], x[BAFieldConstants.BUY_FEE_BPS], x[BAFieldConstants.SELL_FEE_BPS], x[BAFieldConstants.HITS], x[BAFieldConstants.MAX_NET_BPS], x[BAFieldConstants.AVG_NET_BPS], x[BAFieldConstants.FIRST_SEEN], x[BAFieldConstants.LAST_SEEN], x[BAFieldConstants.AVAILABLE_S], x[BAFieldConstants.LONGEST_S]))
            for w in p[BAFieldConstants.WINDOW_LIST]:
                c.execute(BASqlConstants.INSERT_REPORT_WINDOWS,
                          (pid, w[BAFieldConstants.START_TS], w[BAFieldConstants.END_TS], w[BAFieldConstants.DURATION_S], w[BAFieldConstants.MAX_NET_BPS], w[BAFieldConstants.BEST_ROUTE]))
        for t in triangles:
            legs = t[BAFieldConstants.LEGS]
            tid = c.execute(BASqlConstants.INSERT_REPORT_TRIANGLES,
                            (rid, t[BAFieldConstants.OPPORTUNITY_ID], t[BAFieldConstants.EXCHANGE], legs[0], legs[1], legs[2], t[BAFieldConstants.MIN_NET_BPS], t[BAFieldConstants.SAMPLES], t[BAFieldConstants.HITS], t[BAFieldConstants.MAX_NET_BPS], t[BAFieldConstants.AVG_NET_BPS], t[BAFieldConstants.FIRST_SEEN], t[BAFieldConstants.LAST_SEEN], t[BAFieldConstants.AVAILABLE_S], t[BAFieldConstants.LONGEST_S], t[BAFieldConstants.WINDOWS], t[BAFieldConstants.BEST_ROUTE])).lastrowid
            for x in t[BAFieldConstants.ROUTES]:
                rl = x[BAFieldConstants.LEGS]
                c.execute(BASqlConstants.INSERT_REPORT_TRIANGLE_ROUTES,
                          (tid, x[BAFieldConstants.PATH], rl[0][BAFieldConstants.LABEL], rl[0][BAFieldConstants.SIDE], rl[0][BAFieldConstants.LEG_FEE_BPS], rl[1][BAFieldConstants.LABEL], rl[1][BAFieldConstants.SIDE], rl[1][BAFieldConstants.LEG_FEE_BPS], rl[2][BAFieldConstants.LABEL], rl[2][BAFieldConstants.SIDE], rl[2][BAFieldConstants.LEG_FEE_BPS], x[BAFieldConstants.HITS], x[BAFieldConstants.MAX_NET_BPS], x[BAFieldConstants.AVG_NET_BPS], x[BAFieldConstants.FIRST_SEEN], x[BAFieldConstants.LAST_SEEN], x[BAFieldConstants.AVAILABLE_S], x[BAFieldConstants.LONGEST_S]))
            for w in t[BAFieldConstants.WINDOW_LIST]:
                c.execute(BASqlConstants.INSERT_REPORT_TRIANGLE_WINDOWS,
                          (tid, w[BAFieldConstants.START_TS], w[BAFieldConstants.END_TS], w[BAFieldConstants.DURATION_S], w[BAFieldConstants.MAX_NET_BPS], w[BAFieldConstants.BEST_ROUTE]))
    return rid


def delete(rid):
    with tx() as c: need(c, BADatabaseConstants.TABLE_REPORTS, rid); c.execute(BASqlConstants.DELETE_REPORTS_BY_ID, (rid,))
