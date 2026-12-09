"""Processes that run on their own: the monitoring cycle (monitoring/, whose orchestrator/ plans and drives it), the websockets notifier
(notifier/) and the exchange adapters they drive. Every singleton lives in its own class module."""
from . import exchange
from .memory import memory
from .monitoring.orchestrator.BAMonitoringOrchestrator import BAMonitoringOrchestrator, collector
from .monitoring.recording.BAOpportunityEventRecorder import BAOpportunityEventRecorder
from .monitoring.detection.BATriangularOpportunityDetector import BATriangularOpportunityDetector, triangular
from .notifier.BAWebSocketsNotifier import BAWebSocketsNotifier, hub
from .notifier.BAWebSocketsNotifierClient import BAWebSocketsNotifierClient
from .monitoring.orchestrator import BAMonitoringScheduler, BAMonitoringRestRateLimiter, scheduler
