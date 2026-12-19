"""The opportunity event log: one row per rising edge, closed at the first cycle below the opportunity's level.

A gap that dips below the level and returns is two events: the close is written by the cycle that no longer sees the
hit, so `ended_at` is that cycle's timestamp (the last cycle it was still above is `last_seen_at`).
"""
import json

from ..database import tx
from .BARepositoryUtil import now
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.constants.BASqlConstants import BASqlConstants


def _hits(rows):
    return [dict(r) | {BAFieldConstants.LEGS: json.loads(r[BAFieldConstants.LEGS]), BAFieldConstants.FEES_BPS: json.loads(r[BAFieldConstants.FEES_BPS])} for r in rows]


def open_events(opportunity_id):
    """Events of one opportunity that are still open (one row per label)."""
    with tx() as c:
        return c.execute(BASqlConstants.SELECT_OPPORTUNITY_EVENTS_FILTERED, (opportunity_id,)).fetchall()


def sync(opportunity_id, user_id, type_, hits, now_ms):
    """Make the open rows match `hits` (each {label, net_bps, size, size_asset, legs, fees_bps}).

    A hit without an open row starts one; an open row without a hit ends at `now_ms`; the rest are touched in place.
    Returns the rows this call OPENED (a rising edge), in the order of `hits`, in the shape of a listed event row.
    """
    opened = []
    with tx() as c:
        rows = {r[BAFieldConstants.LABEL]: r for r in c.execute(
            BASqlConstants.SELECT_OPPORTUNITY_EVENTS_FILTERED_2, (opportunity_id,))}
        for h in hits:
            label = h[BAFieldConstants.LABEL]
            legs, fees = h.get(BAFieldConstants.LEGS) or [], h.get(BAFieldConstants.FEES_BPS) or []
            legs_json, fees_json = json.dumps(legs, ensure_ascii=False), json.dumps(fees, ensure_ascii=False)
            old = rows.get(label)
            if old:
                c.execute(BASqlConstants.UPDATE_EVENT_TOUCH,
                          (now_ms, max(float(old[BAFieldConstants.NET_BPS_MAX]), float(h[BAFieldConstants.NET_BPS])), h.get(BAFieldConstants.SIZE), h.get(BAFieldConstants.SIZE_ASSET), legs_json, fees_json, old[BAFieldConstants.ID]))
            else:
                net = float(h[BAFieldConstants.NET_BPS])
                i = c.execute(BASqlConstants.INSERT_EVENT,
                              (opportunity_id, user_id, type_, label, now_ms, now_ms, net, net,
                               h.get(BAFieldConstants.SIZE), h.get(BAFieldConstants.SIZE_ASSET), legs_json, fees_json)).lastrowid
                opened.append({BAFieldConstants.ID: i, BAFieldConstants.OPPORTUNITY_ID: opportunity_id, BAFieldConstants.USER_ID: user_id,
                               BAFieldConstants.TYPE: type_, BAFieldConstants.LABEL: label, BAFieldConstants.STARTED_AT: now_ms, BAFieldConstants.LAST_SEEN_AT: now_ms,
                               BAFieldConstants.ENDED_AT: None, BAFieldConstants.NET_BPS_START: net, BAFieldConstants.NET_BPS_MAX: net,
                               BAFieldConstants.SIZE: h.get(BAFieldConstants.SIZE), BAFieldConstants.SIZE_ASSET: h.get(BAFieldConstants.SIZE_ASSET),
                               BAFieldConstants.LEGS: legs, BAFieldConstants.FEES_BPS: fees, BAFieldConstants.SEEN: 0})
        for label, r in rows.items():
            if not any(h[BAFieldConstants.LABEL] == label for h in hits):
                c.execute(BASqlConstants.UPDATE_OPPORTUNITY_EVENTS_BY_ID, (now_ms, r[BAFieldConstants.ID]))
    return opened


def list_all(user_id=None, unread_only=False, limit=200):
    """Newest first; `user_id=None` = every user (an administrator's all-users list)."""
    q = BASqlConstants.SELECT_OPPORTUNITY_EVENTS_BY_USER + (BAFieldConstants.AND_SEEN_0 if unread_only else BAPatternConstants.EMPTY) + BASqlConstants.ORDER_4
    with tx() as c:
        return _hits(c.execute(q, (user_id, user_id, limit)).fetchall())


def unread(user_id=None):
    with tx() as c:
        return c.execute(BASqlConstants.SELECT_OPPORTUNITY_EVENTS_BY_USER_COUNT, (user_id, user_id)).fetchone()[BAFieldConstants.N]


def mark_seen(user_id):
    with tx() as c:
        c.execute(BASqlConstants.UPDATE_OPPORTUNITY_EVENTS_BY_USER, (user_id, user_id))


def get(event_id):
    with tx() as c:
        r = c.execute(BASqlConstants.SELECT_OPPORTUNITY_EVENTS_BY_ID, (event_id,)).fetchone()
        return _hits([r])[0] if r else None


def prune(days):
    """Delete events that ended longer ago than the quote retention (`collector.history_days`, the same window as quote_history).
    An event that is still open (ended_at NULL) is never touched."""
    with tx() as c:
        return c.execute(BASqlConstants.DELETE_OPPORTUNITY_EVENTS_FILTERED, (now() - int(days * 86400 * 1000),)).rowcount


def close_unwatched(opportunity_ids, now_ms):
    """End every open event whose opportunity is no longer watched (disabled or deleted); a deleted row has opportunity_id NULL."""
    ids = list(opportunity_ids)
    with tx() as c:
        if ids:
            marks = BAPatternConstants.COMMA.join(BAPatternConstants.SQL_PLACEHOLDER * len(ids))
            c.execute(f"{BASqlConstants.UPDATE_OPPORTUNITY_EVENTS}{marks}{BAPatternConstants.CLOSE_PAREN_TWICE}", (now_ms, *ids))
        else:
            c.execute(BASqlConstants.UPDATE_OPPORTUNITY_EVENTS_FILTERED, (now_ms,))
