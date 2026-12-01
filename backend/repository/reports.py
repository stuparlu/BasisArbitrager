"""Saved arbitrage reports (tables reports, report_pairs, report_routes, report_windows). A report is written once, in one transaction."""
from ..db import tx
from ._util import need, now

_PAIR_COLS = "id, pair_id, pair, samples, hits, max_net_bps, avg_net_bps, first_seen, last_seen, available_s, longest_s, windows, best_route"


def list_all(user_id):
    with tx() as c:
        return [dict(r) for r in c.execute("""SELECT r.*, (SELECT COUNT(*) FROM report_pairs p WHERE p.report_id=r.id) AS pairs_found
                                              FROM reports r WHERE (? IS NULL OR r.user_id=?) ORDER BY r.id DESC""", (user_id, user_id))]


def get(rid):
    """Report with its pairs, each pair with its routes and windows; None when missing."""
    with tx() as c:
        r = c.execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
        if not r: return None
        pairs = [dict(p) for p in c.execute(f"SELECT {_PAIR_COLS} FROM report_pairs WHERE report_id=? ORDER BY id", (rid,))]
        for p in pairs:
            p["routes"] = [dict(x) for x in c.execute("""SELECT buy_label, sell_label, buy_fee_bps, sell_fee_bps, hits, max_net_bps, avg_net_bps, first_seen, last_seen, available_s, longest_s
                                                         FROM report_routes WHERE report_pair_id=? ORDER BY max_net_bps DESC, id""", (p["id"],))]
            p["window_list"] = [dict(x) for x in c.execute("SELECT start_ts, end_ts, duration_s, max_net_bps, best_route FROM report_windows WHERE report_pair_id=? ORDER BY start_ts", (p["id"],))]
        return dict(r) | {"pairs": pairs}


def save(user_id, name, period_from, period_to, min_net_bps, pairs_checked, samples, pairs):
    """pairs: [{pair_id, pair, samples, hits, max_net_bps, avg_net_bps, first_seen, last_seen, available_s, longest_s, windows, best_route,
    routes: [...], window_list: [...]}]. Everything or nothing."""
    with tx() as c:
        need(c, "users", user_id, "user")
        rid = c.execute("INSERT INTO reports(user_id, name, period_from, period_to, min_net_bps, pairs_checked, samples, created_at) VALUES(?,?,?,?,?,?,?,?)",
                        (user_id, name, period_from, period_to, min_net_bps, pairs_checked, samples, now())).lastrowid
        for p in pairs:
            pid = c.execute("""INSERT INTO report_pairs(report_id, pair_id, pair, samples, hits, max_net_bps, avg_net_bps, first_seen, last_seen, available_s, longest_s, windows, best_route)
                               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (rid, p["pair_id"], p["pair"], p["samples"], p["hits"], p["max_net_bps"], p["avg_net_bps"], p["first_seen"], p["last_seen"], p["available_s"], p["longest_s"], p["windows"], p["best_route"])).lastrowid
            for x in p["routes"]:
                c.execute("""INSERT INTO report_routes(report_pair_id, buy_label, sell_label, buy_fee_bps, sell_fee_bps, hits, max_net_bps, avg_net_bps, first_seen, last_seen, available_s, longest_s)
                             VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                          (pid, x["buy_label"], x["sell_label"], x["buy_fee_bps"], x["sell_fee_bps"], x["hits"], x["max_net_bps"], x["avg_net_bps"], x["first_seen"], x["last_seen"], x["available_s"], x["longest_s"]))
            for w in p["window_list"]:
                c.execute("INSERT INTO report_windows(report_pair_id, start_ts, end_ts, duration_s, max_net_bps, best_route) VALUES(?,?,?,?,?,?)",
                          (pid, w["start_ts"], w["end_ts"], w["duration_s"], w["max_net_bps"], w["best_route"]))
    return rid


def delete(rid):
    with tx() as c: need(c, "reports", rid, "report"); c.execute("DELETE FROM reports WHERE id=?", (rid,))
