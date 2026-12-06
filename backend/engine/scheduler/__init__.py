"""Decides, every collector cycle, how each watched market is served (websocket snapshot or queued REST fetch) and within which request budget."""
from .registry import Registry
from .scheduler import Scheduler, scheduler
