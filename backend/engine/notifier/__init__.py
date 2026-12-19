"""The engine's notifiers: BAWebSocketsNotifier fans the pushed topics out to the connected tabs, one BAWebSocketsNotifierClient
per tab; the notification services are one BANotificationHandler per service, looked up by notifiers.service through HANDLERS."""
from .BAEmailNotificationHandler import BAEmailNotificationHandler
from .BANotificationHandler import BANotificationHandler
from .BAWebSocketsNotifier import BAWebSocketsNotifier, hub
from .BAWebSocketsNotifierClient import BAWebSocketsNotifierClient

HANDLERS: dict[str, BANotificationHandler] = {h.service: h for h in (BAEmailNotificationHandler(),)}


def get(service):
    """The notification handler of a notifier's service, or None."""
    return HANDLERS.get(service)


from .BAEventNotifier import BAEventNotifier, event_notifier      # noqa: E402  (after HANDLERS: the dispatcher reads the registry late)
