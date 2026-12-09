"""Literals of the database layer: every number a call site would otherwise carry as a magic value.
Read as `BADatabaseLiterals.GATE_WAIT_S`; the changeable ones stay settings (`db.max_connections`), these are the fixed
timeouts and retry steps of the driver and the connection gate."""


class BADatabaseLiterals:
    """One class per literals type, the class named after the file."""

    GATE_WAIT_S = 30                  # how long BADatabaseGate.hold() waits for a free slot before it raises
    GATE_LIMIT = 20                   # slots before repository.settings pushes the setting db.max_connections
    CONNECT_TIMEOUT_S = 10            # psycopg connect_timeout
    CONNECT_RETRY_S = 1               # pause between two connection attempts while the database container starts
