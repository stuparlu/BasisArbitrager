"""Opportunity events: the log of rising edges the collector detected, and the unread counter of the Events view."""
from ..repository.BAEventsRepository import BAEventsRepository as events


def list_events(user_id=None, unread_only=False, limit=200):
    return dict(events=events.list_all(user_id, unread_only, limit), unread=events.unread(user_id))


def mark_seen(user_id=None):
    events.mark_seen(user_id)
    return dict(unread=events.unread(user_id))
