"""The interface every opportunity implements: one row of `opportunities` (id, user_id, type, min_net_bps, enabled, created_at)
plus whatever its own row adds — a cross opportunity an `exchange_ids` list and its `pair`, a triangular one `exchange_id` and the
three `market_*_id` — and the markets the collector must quote for it.

THE OPPORTUNITY IS THE ROW: the repository read model hands it a dict (no entity class mirrors `opportunities` any more), every key
of that dict becomes an attribute, and the object answers `markets()` and `view()`. The scheduler asks every opportunity for its
markets and dedups them: one market shared by two opportunities is quoted once.
"""
from ...common.constants.BAFieldConstants import BAFieldConstants
from ...common.constants.BAPatternConstants import BAPatternConstants


class BAOpportunity:
    """One opportunity row with its behaviour. Subclasses set `type`, may override `markets()` and implement `view()`."""
    type = BAPatternConstants.EMPTY

    def __init__(self, row):
        self.row = row
        for k, v in row.items():
            if not hasattr(type(self), k): setattr(self, k, v)        # a column never shadows the behaviour (markets(), view(), type, market_ids)
        self.enabled = bool(row.get(BAFieldConstants.ENABLED))
        self.min_net_bps = row.get(BAFieldConstants.MIN_NET_BPS, row.get(BAFieldConstants.MIN_GAP_BPS))
        self.min_gap_bps = self.min_net_bps                      # the API keeps the field name the UI was built with

    @classmethod
    def from_row(cls, row):
        """The object of a repository row (BAOpportunityLoader picks the subclass by the row's `type`)."""
        return cls(row)

    def markets(self):
        """The markets that must be quoted for this opportunity (one dict per pair_markets row)."""
        return self.row.get(BAFieldConstants.MARKETS) or []

    def view(self):
        """The data the API returns for this opportunity — the names the UI already reads."""
        raise NotImplementedError
