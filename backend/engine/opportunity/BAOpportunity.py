"""The interface every opportunity implements: one row of the `opportunities` table (id, user_id, type, min_net_bps, enabled)
plus the markets the collector must quote for it.

An opportunity is not a stored entity: the repository hands it a read-model dict that already contains its markets, so this
object adds behaviour (markets(), later evaluate()/view()/detect()) and the `type` every subclass answers. The scheduler asks
every opportunity for its markets and dedups them: one market shared by two opportunities is quoted once."""
from ...common.constants.BAFieldConstants import BAFieldConstants
from ...common.constants.BAPatternConstants import BAPatternConstants


class BAOpportunity:
    """Interface of one opportunity (the base `opportunities` row). Subclasses answer markets() and set `type`."""
    type = BAPatternConstants.EMPTY

    def __init__(self, row):
        self.row = row
        self.id, self.user_id, self.enabled = row[BAFieldConstants.ID], row[BAFieldConstants.USER_ID], row[BAFieldConstants.ENABLED]
        self.min_net_bps = row[BAFieldConstants.MIN_NET_BPS]

    def markets(self):
        """The markets that must be quoted for this opportunity (one dict per pair_markets row)."""
        return self.row[BAFieldConstants.MARKETS]

    def evaluate(self, board, now_ms):
        """Current result from the BAEvaluationBoard (cross: routes; triangular: triangles). Implemented in the steps that use it."""
        raise NotImplementedError

    def view(self):
        """The data its card shows, pushed to the browser."""
        raise NotImplementedError

    def detect(self, result):
        """Rising-edge events to store. Implemented with the event log."""
        raise NotImplementedError
