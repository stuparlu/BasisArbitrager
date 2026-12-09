"""The engine's in-memory state, one façade: `memory` (BAMemoryStore). Nothing outside this package imports a part."""
from .BAMemoryPart import BAMemoryPart
from .BAMemoryStore import BAMemoryStore, memory
