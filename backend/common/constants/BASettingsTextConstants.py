"""Group, label, unit and help text of every setting (keyed by the setting key path).

Read as `BASettingsTextConstants.settings.<group>.<key>`; a missing key fails at once. Machinery: common/text/; spec: docs/backend/diagrams/strings.mmd."""
from ...common.text import BATextGroup


class BASettingsTextConstants:
    """Texts of the `settings` category (key path `settings.<group>.<key>`)."""

    settings = BATextGroup("settings", {
        "kind": {"int": "a whole number", "float": "a number"},
        "unit": {
            "none": "",
            "second": "s",
            "bps": "bps",
            "usd": "USD",
            "levels": "levels",
            "legs": "legs",
            "entries": "entries",
            "minute": "min",
            "points": "points",
            "windows": "windows",
            "characters": "characters",
            "hour": "h",
            "days": "days",
            "threads": "threads",
            "perSecond": "/s",
        },
        "group": {
            "dex": "DEX: {label}",
            "scheduler": "Scheduler: {label}",
            "collector": "Collector",
            "frontend": "Frontend",
            "liveUpdates": "Live updates",
            "liveBooks": "Live books",
            "history": "History",
            "reports": "Reports",
            "authentication": "Authentication",
            "defaultFees": "Default taker fees",
            "triangular": "Triangular",
            "database": "Database",
            "http": "HTTP",
            "log": "Logging",
        },
        "label": {
            "collector": {
                "enabled": "Collecting",
                "workers": "Runners",
                "interval_s": "Cycle interval",
                "max_quote_age_s": "Max quote age",
                "history_days": "Keep history",
                "prune_every_s": "Prune every",
            },
            "ui": {"live_ticks_max": "Live chart ticks kept"},
            "ws": {"recheck_s": "Session re-check", "send_timeout_s": "Send timeout", "push_hz": "Pushes per second"},
            "book": {"max_depth": "Max order-book depth"},
            "history": {
                "max_minutes": "Max chart window",
                "default_points": "Default chart points",
                "max_points": "Max chart points",
            },
            "reports": {"max_windows": "Windows kept per pair"},
            "auth": {
                "password_min_len": "Minimum password length",
                "session_idle_h": "Idle session timeout",
                "session_max_days": "Maximum session age",
                "max_failures": "Failed logins before lockout",
                "lockout_window_s": "Lockout window",
            },
            "fee": {
                "default_dex_bps": "DEX market",
                "default_spot_bps": "Spot market",
                "default_perp_bps": "Perp market",
            },
            "cycles": {"max_len": "Longest cycle", "max_rows": "Cycles shown"},
            "tri": {"max_rows": "Triangles shown per watch", "max_triangles": "Triangles per watch"},
            "db": {"max_connections": "Max connections"},
            "http": {"timeout_s": "Request timeout", "max_attempts": "Attempts on 429", "backoff_s": "Backoff step"},
            "dex": {
                "quote_usd": "Quote size",
                "validate_usd": "Validation size",
                "gas_usd": "Network fee per swap",
                "max_quote_age_s": "Max quote age",
                "price_max_age_s": "Token price refresh",
                "max_attempts": "Attempts per quote",
                "retry_backoff_s": "Retry backoff step",
            },
            "sched": {"rps": "Requests per second", "concurrent": "Concurrent requests"},
            "log": {"enabled": "Logging", "level": "Level", "retain_days": "Keep log files"},
        },
        "help": {
            "collector": {
                "enabled": "Collector on/off. Survives restarts: when on, the backend starts collecting by itself after a restart.",
                "workers": "Runners fetch and store quotes in parallel, each writing its own results in one database transaction (1 = one after another). Each exchange also has its own request budget (Scheduler settings).",
                "interval_s": "Collector cycles start this far apart. A cycle that takes longer is followed by the next one at once (counted as an overrun).",
                "max_quote_age_s": "A quote older than this is still shown but no longer used for gaps and alerts (a leg that stopped updating must not fake a gap). 0 = no limit. Suggested: 3 x the cycle interval.",
                "history_days": "Quote history older than this is pruned.",
                "prune_every_s": "How often old history is deleted.",
            },
            "ui": {"live_ticks_max": "Browser-side ticks kept per market on the Live market chart."},
            "ws": {
                "recheck_s": "How often an open live connection re-checks that its session is still valid (logout, expiry, deleted user end it).",
                "send_timeout_s": "A browser that does not take a pushed message within this time is disconnected (it reconnects by itself).",
                "push_hz": "At most this many dashboard updates per second are sent to the browsers while the collector fetches new quotes.",
            },
            "book": {"max_depth": "Upper limit of the depth parameter: the live book is fetched at the deepest depth somebody asks for."},
            "history": {
                "max_minutes": "Upper limit of the minutes parameter of history charts.",
                "default_points": "Points returned when a chart does not ask for a number.",
                "max_points": "Upper limit of the points parameter (downsampling keeps spikes).",
            },
            "reports": {
                "max_windows": "A report keeps the longest availability windows of each pair up to this number (the totals still count all of them).",
            },
            "auth": {
                "password_min_len": "Applies to new passwords (create user, set password, change password).",
                "session_idle_h": "A session unused for this long ends.",
                "session_max_days": "A session ends this long after login, however active.",
                "max_failures": "Failed logins per user name (or per address) inside the window before further attempts get 429.",
                "lockout_window_s": "Failures are counted over this period; a lockout ends when the old failures fall out of it.",
            },
            "fee": {
                "default_dex_bps": "Used when a market is added without a fee.",
                "default_spot_bps": "Used when a market is added without a fee.",
                "default_perp_bps": "Used when a market is added without a fee.",
            },
            "tri": {
                "max_rows": "How many of the best triangles at or above a triangular watch's level the dashboard lists.",
                "max_triangles": "Upper limit of the triangles looked at for one triangular watch (a guard against a huge watchlist on one exchange).",
            },
            "db": {
                "max_connections": "Most database connections the backend opens at the same time (request threads and collector runners share them); a thread that needs one waits for a free slot. Keep it below the PostgreSQL max_connections.",
            },
            "http": {
                "timeout_s": "Timeout of every exchange API call.",
                "max_attempts": "Tries per GET when the exchange answers 429 (too many requests).",
                "backoff_s": "Wait after the n-th 429 is n times this.",
            },
            "dex": {
                "quote_usd": "Size of the two {label} swap quotes (sell and buy) that make the bid and ask of a market.",
                "validate_usd": "Swap size probed when a {label} market is added: a token without a route at this size is refused.",
                "gas_usd": "What one {label} swap costs on the network, in USD (0 for a gasless route). It is added to the cost of every route that has a swap here: gas / quote size, in bps.",
                "max_quote_age_s": "A {label} quote older than this is shown but not used for gaps. 0 = use the global Max quote age (Admin > Settings).",
                "price_max_age_s": "{label} quotes carry no USD values: token prices (used to size the quotes) are fetched again when older than this.",
                "max_attempts": "Tries on 429 or 5xx.",
                "retry_backoff_s": "Wait after the n-th failed try is n times this (a 429 with a rate-limit reset time waits until then instead).",
            },
            "sched": {
                "rps": "Budget of {label} REST calls per second, spent each collector cycle (a batch call counts as one); rows that do not fit wait for the next cycle, oldest quote first.",
                "concurrent": "Most {label} calls in flight at the same time, however many runners there are.",
            },
            "log": {
                "enabled": "Writes the log files into the backend's logs folder. The level 'none' silences logging as well.",
                "level": "Lowest level written: none = nothing, error, warning, info, debug (the most detailed).",
                "retain_days": "Day files, and the records of server.log, older than this are deleted.",
            },
        },
    })
