"""Registry of every tweakable setting: key, group, type, default and allowed range. The database (table `settings`) stores only the
values the admin changed; everything else uses the default here. Add a setting = add a line here (no migration needed)."""
from dataclasses import dataclass




@dataclass(frozen=True)
class Setting:
    key: str
    group: str
    label: str
    type: str               # 'int' | 'float' | 'bool'
    default: object
    min: float | None = None
    max: float | None = None
    unit: str = ""
    help: str = ""

    def parse(self, raw):
        """Text/number from the API or the database -> typed value, or ValueError naming the key."""
        k = self.key
        if self.type == "bool":
            if isinstance(raw, bool): return raw
            if str(raw).strip().lower() in ("1", "true", "yes", "on"): return True
            if str(raw).strip().lower() in ("0", "false", "no", "off"): return False
            raise ValueError(f"{k} must be true or false")
        try:
            if isinstance(raw, bool): raise ValueError
            f = float(raw)
            if f != f or f in (float("inf"), float("-inf")): raise ValueError
            if self.type == "int":
                if f != int(f): raise ValueError
                v = int(f)
            else: v = f
        except (TypeError, ValueError):
            raise ValueError(f"{k} must be {'a whole number' if self.type == 'int' else 'a number'}")
        if (self.min is not None and v < self.min) or (self.max is not None and v > self.max):
            raise ValueError(f"{k} must be between {self.min:g} and {self.max:g}")
        return v

    def dump(self, v):
        """Typed value -> the text stored in the database."""
        if self.type == "bool": return "1" if v else "0"
        return repr(v)

    def public(self, v):
        """Typed value -> what the API returns (the value itself)."""
        return v


def _s(*a, **k): return Setting(*a, **k)


def _feed(ex, label, streams, batch, pause, ping, age, markets, books):
    """Limits of one exchange's websocket feed. They are the exchange's rules (look them up in its API docs), so they are settings: when the exchange changes a limit nobody edits code."""
    g = f"Feed: {label}"
    return [
        _s(f"feed.{ex}.max_streams", g, "Streams per connection", "int", streams, 1, 100000, "", f"{label} allows this many topics on one connection; more are spread over extra connections."),
        _s(f"feed.{ex}.subscribe_batch", g, "Topics per subscribe message", "int", batch, 1, 1000, "", "Topics sent in one subscribe or unsubscribe message."),
        _s(f"feed.{ex}.pause_s", g, "Pause between messages", "float", pause, 0, 10, "s", "Wait between two messages sent to the exchange (it limits incoming messages per second)."),
        _s(f"feed.{ex}.ping_s", g, "Ping every", "int", ping, 5, 600, "s", "Keep-alive period; a connection that does not answer is closed and reopened."),
        _s(f"feed.{ex}.max_age_s", g, "Reconnect after", "int", age, 0, 604800, "s", "Open a fresh connection after this long, before the exchange cuts the old one (0 = never)."),
        _s(f"feed.{ex}.max_markets", g, "Max markets streamed", "int", markets, 0, 100000, "", "Markets of this exchange that may stream (lowest market id first); the rest keep using REST. 0 = none."),
        _s(f"feed.{ex}.max_books", g, "Max live books streamed", "int", books, 0, 1000, "", "Live market order books of this exchange that may stream at the same time (one connection each); the rest are fetched over REST. 0 = none."),
    ]


def _dex(ex, label, quote_usd, validate_usd, attempts, backoff, price_age=None):
    """Sizes and retry rules of one DEX adapter (a DexExchange subclass): they are the venue's rules and the user's choice, so they are settings."""
    g = f"DEX: {label}"
    return [
        _s(f"dex.{ex}.quote_usd", g, "Quote size", "float", quote_usd, 10, 1000000, "USD", f"Size of the two {label} swap quotes (sell and buy) that make the bid and ask of a market."),
        _s(f"dex.{ex}.validate_usd", g, "Validation size", "float", validate_usd, 1, 1000000, "USD", f"Swap size probed when a {label} market is added: a token without a route at this size is refused."),
        _s(f"dex.{ex}.gas_usd", g, "Network fee per swap", "float", 0.0, 0, 1000, "USD", f"What one {label} swap costs on the network, in USD (0 for a gasless route). It is added to the cost of every route that has a swap here: gas / quote size, in bps."),
        _s(f"dex.{ex}.max_quote_age_s", g, "Max quote age", "int", 0, 0, 86400, "s", f"A {label} quote older than this is shown but not used for gaps. 0 = use the global Max quote age (Admin > Settings)."),
        *([_s(f"dex.{ex}.price_max_age_s", g, "Token price refresh", "int", price_age, 5, 86400, "s", f"{label} quotes carry no USD values: token prices (used to size the quotes) are fetched again when older than this.")] if price_age else []),
        _s(f"dex.{ex}.max_attempts", g, "Attempts per quote", "int", attempts, 1, 10, "", "Tries on 429 or 5xx."),
        _s(f"dex.{ex}.retry_backoff_s", g, "Retry backoff step", "float", backoff, 0, 30, "s", "Wait after the n-th failed try is n times this (a 429 with a rate-limit reset time waits until then instead)."),
    ]


def _sched(ex, label, rps, concurrent):
    """How hard the collector may call one exchange's REST API. Limits belong to the exchange (read its API docs), so they are settings."""
    g = f"Scheduler: {label}"
    return [
        _s(f"sched.{ex}.rps", g, "Requests per second", "float", rps, 0.1, 10000, "/s", f"Budget of {label} REST calls per second, spent each collector cycle (a batch call counts as one); rows that do not fit wait for the next cycle, oldest quote first."),
        _s(f"sched.{ex}.concurrent", g, "Concurrent requests", "int", concurrent, 1, 64, "", f"Most {label} calls in flight at the same time, however many runners there are."),
    ]


SETTINGS = [
    _s("collector.enabled", "Collector", "Collecting", "bool", False, help="Collector on/off. Survives restarts: when on, the backend starts collecting by itself after a restart."),
    _s("collector.workers", "Collector", "Runners", "int", 1, 1, 16, "threads", "Runners fetch and store quotes in parallel, each writing its own results in one database transaction (1 = one after another). Each exchange also has its own request budget (Scheduler settings)."),
    _s("collector.interval_s", "Collector", "Cycle interval", "int", 10, 5, 3600, "s", "Collector cycles start this far apart. A cycle that takes longer is followed by the next one at once (counted as an overrun)."),
    _s("collector.max_quote_age_s", "Collector", "Max quote age", "int", 30, 0, 86400, "s", "A quote older than this is still shown but no longer used for gaps and alerts (a leg that stopped updating must not fake a gap). 0 = no limit. Suggested: 3 x the cycle interval."),
    _s("collector.history_days", "Collector", "Keep history", "int", 7, 1, 90, "days", "Quote history older than this is pruned."),
    _s("collector.prune_every_s", "Collector", "Prune every", "int", 600, 60, 86400, "s", "How often old history is deleted."),
    _s("ui.live_ticks_max", "Frontend", "Live chart ticks kept", "int", 600, 50, 5000, "points", "Browser-side ticks kept per market on the Live market chart."),
    _s("ws.recheck_s", "Live updates", "Session re-check", "int", 30, 5, 600, "s", "How often an open live connection re-checks that its session is still valid (logout, expiry, deleted user end it)."),
    _s("ws.send_timeout_s", "Live updates", "Send timeout", "int", 10, 1, 300, "s", "A browser that does not take a pushed message within this time is disconnected (it reconnects by itself)."),
    _s("book.ttl_orderbook_s", "Live books", "Order-book cache", "float", 2.0, 0, 60, "s", "Several viewers share one upstream order-book call within this time."),
    _s("book.max_depth", "Live books", "Max order-book depth", "int", 50, 1, 200, "levels", "Upper limit of the depth parameter."),
    _s("book.cache_entries", "Live books", "Cache entries", "int", 200, 10, 10000, "entries", "The live-book cache is emptied when it grows past this."),
    _s("history.max_minutes", "History", "Max chart window", "int", 10080, 10, 525600, "min", "Upper limit of the minutes parameter of history charts."),
    _s("history.default_points", "History", "Default chart points", "int", 600, 20, 20000, "points", "Points returned when a chart does not ask for a number."),
    _s("history.max_points", "History", "Max chart points", "int", 2000, 100, 20000, "points", "Upper limit of the points parameter (downsampling keeps spikes)."),
    _s("reports.max_windows", "Reports", "Windows kept per pair", "int", 100, 10, 5000, "windows", "A report keeps the longest availability windows of each pair up to this number (the totals still count all of them)."),
    _s("auth.password_min_len", "Authentication", "Minimum password length", "int", 10, 6, 128, "characters", "Applies to new passwords (create user, set password, change password)."),
    _s("auth.session_idle_h", "Authentication", "Idle session timeout", "float", 12.0, 0.1, 720, "h", "A session unused for this long ends."),
    _s("auth.session_max_days", "Authentication", "Maximum session age", "float", 14.0, 0.01, 365, "days", "A session ends this long after login, however active."),
    _s("auth.max_failures", "Authentication", "Failed logins before lockout", "int", 5, 1, 100, "", "Failed logins per user name (or per address) inside the window before further attempts get 429."),
    _s("auth.lockout_window_s", "Authentication", "Lockout window", "int", 900, 10, 86400, "s", "Failures are counted over this period; a lockout ends when the old failures fall out of it."),
    _s("fee.default_dex_bps", "Default taker fees", "DEX market", "float", 0.0, 0, 1000, "bps", "Used when a market is added without a fee."),
    _s("fee.default_spot_bps", "Default taker fees", "Spot market", "float", 10.0, 0, 1000, "bps", "Used when a market is added without a fee."),
    _s("fee.default_perp_bps", "Default taker fees", "Perp market", "float", 5.5, 0, 1000, "bps", "Used when a market is added without a fee."),
    _s("cycles.max_len", "DEX cycles", "Longest cycle", "int", 3, 2, 4, "legs", "Longest closed path through the watched DEX markets that is looked at: 2 = buy on one DEX and sell on another, 3 = a triangle."),
    _s("cycles.max_rows", "DEX cycles", "Cycles shown", "int", 10, 1, 100, "", "How many of the best cycles the dashboard lists."),
    _s("db.max_connections", "Database", "Max connections", "int", 20, 1, 500, "", "Most database connections the backend opens at the same time (request threads, collector runners and feeds share them); a thread that needs one waits for a free slot. Keep it below the PostgreSQL max_connections."),
    _s("http.timeout_s", "HTTP", "Request timeout", "int", 15, 2, 120, "s", "Timeout of every exchange API call."),
    _s("http.max_attempts", "HTTP", "Attempts on 429", "int", 4, 1, 10, "", "Tries per GET when the exchange answers 429 (too many requests)."),
    _s("http.backoff_s", "HTTP", "Backoff step", "float", 2.0, 0, 30, "s", "Wait after the n-th 429 is n times this."),
    _s("feed.enabled", "Live feeds", "Exchange websocket feeds", "bool", False, help="Master switch: off closes every exchange websocket and the collector fetches quotes over REST. Each exchange also has its own switch (Admin > Exchanges) and the collector must be on."),
    _s("feed.stale_s", "Live feeds", "Stale after", "int", 30, 5, 3600, "s", "A streamed market that has had no message for this long is fetched over REST instead (a quiet market may need a higher value)."),
    _s("feed.reconnect_min_s", "Live feeds", "Reconnect wait, first", "float", 1.0, 0.1, 60, "s", "Wait before the first reconnect try; it doubles after every failure."),
    _s("feed.reconnect_max_s", "Live feeds", "Reconnect wait, longest", "float", 60.0, 1, 3600, "s", "Upper limit of the reconnect wait."),
    _s("feed.book_idle_s", "Live feeds", "Close idle live book after", "int", 10, 2, 600, "s", "A live order book stream is closed this long after the last viewer left the Live market page."),
    _s("ws.push_hz", "Live updates", "Pushes per second", "int", 4, 1, 20, "/s", "At most this many dashboard updates per second are sent to the browsers while the feeds stream."),
] + _feed("bybit", "Bybit", 500, 10, 0.1, 20, 0, 200, 10) + _feed("binance", "Binance", 1000, 100, 0.25, 20, 86000, 200, 10) \
  + _sched("bybit", "Bybit", 20, 4) + _sched("binance", "Binance", 20, 4) + _sched("jupiter", "Jupiter", 1.5, 2) + _dex("jupiter", "Jupiter", 500.0, 100.0, 3, 1.0) \
  + _sched("raydium", "Raydium", 2, 2) + _dex("raydium", "Raydium", 500.0, 100.0, 3, 1.0, price_age=60) \
  + _sched("kyberswap", "KyberSwap", 1.5, 2) + _dex("kyberswap", "KyberSwap", 500.0, 100.0, 3, 1.0) \
  + _sched("velora", "Velora", 1.5, 2) + _dex("velora", "Velora", 500.0, 100.0, 3, 1.0) \
  + _sched("openocean", "OpenOcean", 0.5, 2) + _dex("openocean", "OpenOcean", 500.0, 100.0, 3, 1.0)
BY_KEY = {s.key: s for s in SETTINGS}
