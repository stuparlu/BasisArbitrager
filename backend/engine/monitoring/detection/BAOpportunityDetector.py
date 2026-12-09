"""The interface of an opportunity detector: it answers the current hits of one opportunity, so the event recorder treats both
types the same way. A stateless detector (cross-exchange) computes them from the BAEvaluationBoard; a stateful one (triangular)
keeps what it computed in the same cycle."""
from abc import ABC, abstractmethod


class BAOpportunityDetector(ABC):
    @abstractmethod
    def hits(self, opportunity, now_ms) -> list[dict]:
        """Every hit of `opportunity` at `now_ms` (label, net_bps, size, size_asset, legs, fees_bps), best first; [] when none."""
