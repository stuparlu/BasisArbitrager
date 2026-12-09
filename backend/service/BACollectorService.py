from ..engine import collector


def get_state(): return collector.snapshot()


def switch(collecting):
    """Collector on/off. Always starts OFF; interval and retention are settings (service.settings)."""
    return collector.configure(collecting)


def refresh_now():
    """Run one collector cycle inside the request."""
    collector.run_cycle(); return collector.snapshot()
