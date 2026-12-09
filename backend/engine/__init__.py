"""Processes that run on their own: the monitoring cycle (monitoring/), the websockets notifier (notifier/), the feeds and the
scheduler, with the exchange adapters they drive. Every singleton lives in its own class module."""
from . import exchanges
from .feeds import BAFeeds, feeds
from .monitoring.BAMonitoringOrchestrator import BAMonitoringOrchestrator, collector
from .monitoring.recording.BAOpportunityEventRecorder import BAOpportunityEventRecorder
from .monitoring.detection.BATriangularOpportunityDetector import BATriangularOpportunityDetector, triangular
from .notifier.BAWebSocketsNotifier import BAWebSocketsNotifier, hub
from .notifier.BAWebSocketsNotifierClient import BAWebSocketsNotifierClient
from .scheduler import BAScheduler, scheduler
