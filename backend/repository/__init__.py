"""Persistence layer: SQL only, one module per table group. Raises LookupError (missing row) and ValueError (constraint failure);
no HTTP, no exchange calls, no business rules."""
from . import accounts, bootstrap, exchanges, pairs, quotes, triangles, users, watchlist
