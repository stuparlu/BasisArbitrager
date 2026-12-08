"""What the collector must quote, as objects: one `Opportunity` per user entry.

The scheduler asks every opportunity for `markets()` and dedups the result (one market shared by two opportunities is
fetched once). Cross-exchange and triangular opportunities differ only in how the repository built their market rows;
`evaluate`, `view` and `detect` are implemented by the steps that use them.
"""
from ..repository import opportunities as repo


class Opportunity:
    """Interface of one opportunity. Subclasses answer markets(); the rest is implemented in the steps that use it."""
    type = ""

    def __init__(self, row):
        self.row = row
        self.id, self.user_id, self.enabled = row["id"], row["user_id"], row["enabled"]
        self.min_net_bps = row["min_net_bps"]

    def markets(self):
        """The markets that must be quoted for this opportunity (one dict per pair_markets row)."""
        return self.row["markets"]

    def evaluate(self, board, now_ms):
        """Current result from the QuoteBoard (cross: routes; triangular: triangles). Implemented in later steps."""
        raise NotImplementedError

    def view(self):
        """The data its card shows, pushed to the browser."""
        raise NotImplementedError

    def detect(self, result):
        """Rising-edge events to store. Implemented with the event log."""
        raise NotImplementedError


class CrossExchangeOpportunity(Opportunity):
    """One pair on the exchanges the user selected."""
    type = "cross"


class TriangularOpportunity(Opportunity):
    """Three spot markets of one exchange, picked by the user."""
    type = "triangular"


def load(user_id=None, enabled_only=True):
    """Build the objects from the database, in the order the repository returns them."""
    return [TriangularOpportunity(r) if r["type"] == "triangular" else CrossExchangeOpportunity(r)
            for r in repo.list_all(user_id, enabled_only=enabled_only)]
