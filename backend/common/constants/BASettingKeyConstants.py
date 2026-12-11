"""Every setting key, as stored in the settings table and read with settings.value(...)."""


class BASettingKeyConstants:
    """Static keys, plus templates for the per-exchange and per-market-type ones: `DEX_QUOTE_USD.format(exchange=name)`."""

    AUTH_LOCKOUT_WINDOW_S = "auth.lockout_window_s"
    AUTH_MAX_FAILURES = "auth.max_failures"
    AUTH_PASSWORD_MIN_LEN = "auth.password_min_len"
    AUTH_SESSION_IDLE_H = "auth.session_idle_h"
    AUTH_SESSION_MAX_DAYS = "auth.session_max_days"
    BOOK_MAX_DEPTH = "book.max_depth"
    COLLECTOR_ENABLED = "collector.enabled"
    COLLECTOR_HISTORY_DAYS = "collector.history_days"
    COLLECTOR_INTERVAL_S = "collector.interval_s"
    COLLECTOR_MAX_QUOTE_AGE_S = "collector.max_quote_age_s"
    COLLECTOR_PRUNE_EVERY_S = "collector.prune_every_s"
    COLLECTOR_WORKERS = "collector.workers"
    DB_MAX_CONNECTIONS = "db.max_connections"
    FEE_DEFAULT_DEX_BPS = "fee.default_dex_bps"
    FEE_DEFAULT_PERP_BPS = "fee.default_perp_bps"
    FEE_DEFAULT_SPOT_BPS = "fee.default_spot_bps"
    HISTORY_DEFAULT_POINTS = "history.default_points"
    HISTORY_MAX_MINUTES = "history.max_minutes"
    HISTORY_MAX_POINTS = "history.max_points"
    HTTP_BACKOFF_S = "http.backoff_s"
    HTTP_MAX_ATTEMPTS = "http.max_attempts"
    HTTP_TIMEOUT_S = "http.timeout_s"
    LOG_ENABLED = "log.enabled"
    LOG_LEVEL = "log.level"
    LOG_RETAIN_DAYS = "log.retain_days"
    REPORTS_MAX_WINDOWS = "reports.max_windows"
    TRI_MAX_ROWS = "tri.max_rows"
    TRI_MAX_TRIANGLES = "tri.max_triangles"
    UI_LIVE_TICKS_MAX = "ui.live_ticks_max"
    WS_PUSH_HZ = "ws.push_hz"
    WS_RECHECK_S = "ws.recheck_s"
    WS_SEND_TIMEOUT_S = "ws.send_timeout_s"

    # one DEX adapter's sizes and retries
    DEX_QUOTE_USD = "dex.{exchange}.quote_usd"
    DEX_VALIDATE_USD = "dex.{exchange}.validate_usd"
    DEX_GAS_USD = "dex.{exchange}.gas_usd"
    DEX_MAX_QUOTE_AGE_S = "dex.{exchange}.max_quote_age_s"
    DEX_PRICE_MAX_AGE_S = "dex.{exchange}.price_max_age_s"
    DEX_MAX_ATTEMPTS = "dex.{exchange}.max_attempts"
    DEX_RETRY_BACKOFF_S = "dex.{exchange}.retry_backoff_s"

    # one exchange's REST budget
    SCHED_RPS = "sched.{exchange}.rps"
    SCHED_CONCURRENT = "sched.{exchange}.concurrent"

    # the default taker fee of a market type (spot, perp, dex market)
    FEE_DEFAULT_BPS = "fee.default_{market_type}_bps"
