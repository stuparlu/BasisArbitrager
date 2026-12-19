"""The opportunity event log, written once per monitoring cycle: close the events of opportunities no longer watched, then ask
each opportunity's detector for its current hits and let the repository open, touch or close the rows.

Detection is per type: the cross-exchange detector prices the routes from the BAEvaluationBoard, the triangular detector returns the
hits it already computed in the same cycle. A failing row is swallowed — the log is a by-product, retried next cycle. The events a
cycle OPENS (a rising edge) go to the event notifier (engine/notifier/BAEventNotifier)."""
from ....repository import BAEventsRepository as events
from ....common.constants.BAVocabularyConstants import BAVocabularyConstants
from ...notifier.BAEventNotifier import event_notifier
from ..detection.BACrossExchangeOpportunityDetector import cross
from ..detection.BATriangularOpportunityDetector import triangular


class BAOpportunityEventRecorder:
    """One pass of the event log per cycle. Never raises."""

    @staticmethod
    def detect(opportunities, now_ms):
        events.close_unwatched([o.id for o in opportunities], now_ms)
        opened = []
        for opportunity in opportunities:
            try:
                detector = triangular if opportunity.type == BAVocabularyConstants.TRIANGULAR else cross
                opened += events.sync(opportunity.id, opportunity.user_id, opportunity.type, detector.hits(opportunity, now_ms), now_ms)
            except Exception: pass                                     # the log is a by-product: a failed row is retried next cycle
        if opened:
            try: event_notifier.notify(opened)
            except Exception: pass
