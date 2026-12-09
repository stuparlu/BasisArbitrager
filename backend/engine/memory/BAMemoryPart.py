"""A slice of the engine's in-memory state. A part holds what the pipeline produced: it never issues SQL and never calls an adapter.
Only BAMemoryStore (the façade, singleton `memory`) is imported from outside this package."""
from abc import ABC, abstractmethod


class BAMemoryPart(ABC):
    """Every part answers `clear()` (forget everything) and `status()` (what the API reports about it)."""

    @abstractmethod
    def clear(self) -> None:
        """Forget everything this part holds."""

    @abstractmethod
    def status(self) -> dict:
        """A small dict for the collector state / the API; never the stored objects themselves."""
