"""Decides, every collector cycle, how each watched market is served (websocket snapshot or queued REST fetch) and within which request budget."""
from .BARegistry import BARegistry
from .BAScheduler import BAScheduler, scheduler
