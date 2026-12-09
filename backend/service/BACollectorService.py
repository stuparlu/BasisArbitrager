from ..engine import collector
from ..repository.BASettingsRepository import BASettingsRepository as settings
from ..common.constants.BASettingKeyConstants import BASettingKeyConstants


def get_state(): return collector.snapshot()


def switch(collecting):
    """Collector on/off. Always starts OFF; interval and retention are settings (service.settings)."""
    return collector.configure(collecting)


def refresh_now():
    """Run one collector cycle inside the request."""
    collector.run_cycle(); return collector.snapshot()


def switch_feeds(enabled):
    """Master switch of the exchange websocket feeds (setting feed.enabled): off closes every feed connection, quotes then come over REST."""
    settings.set_many({BASettingKeyConstants.FEED_ENABLED: bool(enabled)})
    return collector.snapshot(with_errors=False)
