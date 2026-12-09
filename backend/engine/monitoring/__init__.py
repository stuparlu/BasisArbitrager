"""The monitoring cycle: BAMonitoringOrchestrator drives it, detection/ holds one detector per opportunity type, and
BAOpportunityEventRecorder writes their rising edges into the event log."""
from .BAMonitoringOrchestrator import BAMonitoringOrchestrator, collector
from .recording.BAOpportunityEventRecorder import BAOpportunityEventRecorder
from .detection.BACrossExchangeOpportunityDetector import cross
from .detection.BATriangularOpportunityDetector import BATriangularOpportunityDetector, triangular
