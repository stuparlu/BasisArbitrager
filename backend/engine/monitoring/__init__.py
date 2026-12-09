"""The monitoring cycle: orchestrator/ owns it (BAMonitoringOrchestrator drives the cadence, BAMonitoringScheduler plans each cycle),
evaluation/ is the shared arbitrage model, detection/ holds one detector per opportunity type, and BAOpportunityEventRecorder
writes their rising edges into the event log."""
