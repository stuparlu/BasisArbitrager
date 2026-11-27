from ..engine import collector


def get_state(): return collector.snapshot()


def update_settings(collecting=None, interval_s=None, history_days=None):
    if interval_s is not None and not 5 <= interval_s <= 3600: raise ValueError("interval_s must be 5-3600")
    if history_days is not None and not 1 <= history_days <= 90: raise ValueError("history_days must be 1-90")
    return collector.configure(collecting, interval_s, history_days)


def refresh_now():
    """Run one collector cycle inside the request."""
    collector.run_cycle(); return collector.snapshot()
