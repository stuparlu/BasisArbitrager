"""Fixed numbers of the engine: loop and pacing sleeps, thread join timeouts, hub slot counts and the graph search limits.
Everything a venue can change (intervals, request budgets) is a setting, not here."""


class BAEngineLiterals:
    """One class per literals type, the class named after the file."""

    BOOK_DEMAND_IDLE_CYCLES = 3       # memory: a live book stays in demand this many cycles after the last view of it
    BOOK_STALE_CYCLES = 3             # memory: a wanted book older than this many cycles counts as stale in the state

    CYCLE_SLEEP_S = 0.2               # pause at the end of every collector loop pass: never a hot loop, whatever the settings say
    CYCLE_PACE_STEP_S = 1             # longest single sleep while the collector waits for the next cycle
    CYCLE_DEFAULT_INTERVAL_S = 5      # interval used when the setting cannot be read (database unreachable)
    PROCESS_JOIN_S = 3                # how long stop() waits for the thread to end
    HUB_ERROR_SLOTS = 16              # hub: rotating slots for subscription errors (each says something else)
    HUB_BURST_DIVISOR_S = 1           # hub: a burst of writes costs at most ws.push_hz passes a second
    SEARCH_LIMIT = 50_000             # graph: stop after that many cycles (guard against a huge board)
    SMTP_PORT = 587                   # e-mail notification: the port when the notifier's config has none
    SMTP_TIMEOUT_S = 15               # e-mail notification: socket timeout of one SMTP connection
    NOTIFY_QUEUE_MAX = 100            # messages waiting for the notification worker; beyond this a message is dropped (logged)
    NOTIFY_FLUSH_S = 5                # BAEventNotifier.flush() waits at most this long for the queue to drain (tests)
