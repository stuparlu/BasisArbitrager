"""The websockets notifier: BAWebSocketsNotifier fans the pushed topics out to the connected tabs, one BAWebSocketsNotifierClient
per tab."""
from .BAWebSocketsNotifier import BAWebSocketsNotifier, hub
from .BAWebSocketsNotifierClient import BAWebSocketsNotifierClient
