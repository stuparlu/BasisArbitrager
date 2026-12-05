"""Processes that run on their own: the collector and the exchange adapters it drives. If the backend goes async, it happens here."""
from . import exchanges
from .collector import Collector, collector
from .hub import Client, Hub, hub
from .feeds import Feeds, feeds
