"""The opportunity event log: one row per rising edge, closed at the first cycle below the opportunity's level.

A gap that dips below the level and returns is two events: the close is written by the cycle that no longer sees the
hit, so `ended_at` is that cycle's timestamp (the last cycle it was still above is `last_seen_at`).
"""
import json

from ..db import tx


def _hits(rows):
    return [dict(r) | {"legs": json.loads(r["legs"]), "fees_bps": json.loads(r["fees_bps"])} for r in rows]


def open_events(opportunity_id):
    """Events of one opportunity that are still open (one row per label)."""
    with tx() as c:
        return c.execute("SELECT * FROM opportunity_events WHERE opportunity_id=? AND ended_at IS NULL ORDER BY id", (opportunity_id,)).fetchall()


def sync(opportunity_id, user_id, type_, hits, now_ms):
    """Make the open rows match `hits` (each {label, net_bps, size, size_asset, legs, fees_bps}).

    A hit without an open row starts one; an open row without a hit ends at `now_ms`; the rest are touched in place.
    """
    with tx() as c:
        rows = {r["label"]: r for r in c.execute(
            "SELECT id, label, net_bps_start, net_bps_max FROM opportunity_events WHERE opportunity_id=? AND ended_at IS NULL", (opportunity_id,))}
        for h in hits:
            label = h["label"]
            legs, fees = json.dumps(h.get("legs") or [], ensure_ascii=False), json.dumps(h.get("fees_bps") or [], ensure_ascii=False)
            old = rows.get(label)
            if old:
                c.execute("""UPDATE opportunity_events SET last_seen_at=?, net_bps_max=?, size=?, size_asset=?, legs=?, fees_bps=?
                             WHERE id=?""",
                          (now_ms, max(float(old["net_bps_max"]), float(h["net_bps"])), h.get("size"), h.get("size_asset"), legs, fees, old["id"]))
            else:
                c.execute("""INSERT INTO opportunity_events(opportunity_id, user_id, type, label, started_at, last_seen_at,
                                                             net_bps_start, net_bps_max, size, size_asset, legs, fees_bps)
                             VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                          (opportunity_id, user_id, type_, label, now_ms, now_ms, float(h["net_bps"]), float(h["net_bps"]),
                           h.get("size"), h.get("size_asset"), legs, fees))
        for label, r in rows.items():
            if not any(h["label"] == label for h in hits):
                c.execute("UPDATE opportunity_events SET ended_at=? WHERE id=?", (now_ms, r["id"]))


def list_all(user_id=None, unread_only=False, limit=200):
    """Newest first; `user_id=None` = every user (an administrator's all-users list)."""
    q = "SELECT * FROM opportunity_events WHERE (? IS NULL OR user_id=?)" + (" AND seen=0" if unread_only else "") + " ORDER BY started_at DESC, id DESC LIMIT ?"
    with tx() as c:
        return _hits(c.execute(q, (user_id, user_id, limit)).fetchall())


def unread(user_id=None):
    with tx() as c:
        return c.execute("SELECT COUNT(*) AS n FROM opportunity_events WHERE (? IS NULL OR user_id=?) AND seen=0", (user_id, user_id)).fetchone()["n"]


def mark_seen(user_id):
    with tx() as c:
        c.execute("UPDATE opportunity_events SET seen=1 WHERE (? IS NULL OR user_id=?)", (user_id, user_id))


def get(event_id):
    with tx() as c:
        r = c.execute("SELECT * FROM opportunity_events WHERE id=?", (event_id,)).fetchone()
        return _hits([r])[0] if r else None


def close_unwatched(opportunity_ids, now_ms):
    """End every open event whose opportunity is no longer watched (disabled or deleted); a deleted row has opportunity_id NULL."""
    ids = list(opportunity_ids)
    with tx() as c:
        if ids:
            marks = ",".join("?" * len(ids))
            c.execute(f"UPDATE opportunity_events SET ended_at=? WHERE ended_at IS NULL AND (opportunity_id IS NULL OR opportunity_id NOT IN ({marks}))", (now_ms, *ids))
        else:
            c.execute("UPDATE opportunity_events SET ended_at=? WHERE ended_at IS NULL", (now_ms,))
