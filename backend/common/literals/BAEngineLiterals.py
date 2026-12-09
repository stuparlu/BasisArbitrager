"""Fixed numbers of the engine: loop and pacing sleeps, thread join timeouts, hub slot counts, the graph search limits and the
websocket socket sizes. Everything a venue can change (intervals, stream limits, request budgets) is a setting, not here."""


class BAEngineLiterals:
    """One class per literals type, the class named after the file."""

    CYCLE_SLEEP_S = 0.2               # pause at the end of every collector loop pass: never a hot loop, whatever the settings say
    CYCLE_PACE_STEP_S = 1             # longest single sleep while the collector waits for the next cycle
    CYCLE_DEFAULT_INTERVAL_S = 5      # interval used when the setting cannot be read (database unreachable)
    PROCESS_JOIN_S = 3                # how long stop() waits for the thread to end
    PLAN_EVERY_S = 5.0                # feeds: safety re-plan; a write calls resync() and is applied at once
    HUB_BOOK_MIN_WAIT_S = 0.2         # hub: shortest pause between two live-book pushes
    HUB_ERROR_SLOTS = 16              # hub: rotating slots for subscription errors (each says something else)
    HUB_BURST_DIVISOR_S = 1           # hub: a burst of writes costs at most ws.push_hz passes a second
    SEARCH_MAX_LEN = 3                # graph: longest cycle the finder walks (a triangle)
    SEARCH_LIMIT = 50_000             # graph: stop after that many cycles (guard against a huge board)
    SOCKET_OPEN_TIMEOUT_S = 15        # websocket connect timeout
    SOCKET_MAX_MESSAGE_BYTES = 2 ** 20
    BACKOFF_JITTER_MIN = 0.8          # reconnect backoff is multiplied by [0.8, 1.2) so two connections never retry in step
    BACKOFF_JITTER_SPAN = 0.4
