"""Shared by every exchange adapter: the Exchange base class, BookStream and a REST helper."""
from .base import BookGap, BookStream, Exchange
from .http import get_json
