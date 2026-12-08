"""Registry of every tweakable setting: key, group, type, default and allowed range. The database (table `settings`) stores only the
values the admin changed; everything else uses the default here. Add a setting = add a line here (no migration needed).
Every text (group, label, unit, help) comes from strings.py, category `settings`, keyed by the setting key path."""
from dataclasses import dataclass
from ..strings import T
from ..util.errors import BadRequest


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
            raise BadRequest(T.errors.setting.notBool, key=k)
        try:
            if isinstance(raw, bool): raise ValueError
            f = float(raw)
            if f != f or f in (float("inf"), float("-inf")): raise ValueError
            if self.type == "int":
                if f != int(f): raise ValueError
                v = int(f)
            else: v = f
        except (TypeError, ValueError):
            raise BadRequest(T.errors.setting.notNumber, key=k, kind=T.settings.kind.int if self.type == "int" else T.settings.kind.float)
        if (self.min is not None and v < self.min) or (self.max is not None and v > self.max):
            raise BadRequest(T.errors.setting.outOfRange, key=k, min=f'{self.min:g}', max=f'{self.max:g}')
        return v

    def dump(self, v):
        """Typed value -> the text stored in the database."""
        if self.type == "bool": return "1" if v else "0"
        return repr(v)

    def public(self, v):
        """Typed value -> what the API returns (the value itself)."""
        return v


G, L, H, U = T.settings.group, T.settings.label, T.settings.help, T.settings.unit


def _s(*a, **k): return Setting(*a, **k)


def _feed(ex, label, streams, batch, pause, ping, age, markets, books):
    """Limits of one exchange's websocket feed. They are the exchange's rules (look them up in its API docs), so they are settings: when the exchange changes a limit nobody edits code."""
    g, h = G.feed.fill(label=label), lambda t: t.fill(label=label)
    return [
        _s(f"feed.{ex}.max_streams", g, L.feed.max_streams, "int", streams, 1, 100000, U.none, h(H.feed.max_streams)),
        _s(f"feed.{ex}.subscribe_batch", g, L.feed.subscribe_batch, "int", batch, 1, 1000, U.none, H.feed.subscribe_batch),
        _s(f"feed.{ex}.pause_s", g, L.feed.pause_s, "float", pause, 0, 10, U.second, H.feed.pause_s),
        _s(f"feed.{ex}.ping_s", g, L.feed.ping_s, "int", ping, 5, 600, U.second, H.feed.ping_s),
        _s(f"feed.{ex}.max_age_s", g, L.feed.max_age_s, "int", age, 0, 604800, U.second, H.feed.max_age_s),
        _s(f"feed.{ex}.max_markets", g, L.feed.max_markets, "int", markets, 0, 100000, U.none, H.feed.max_markets),
        _s(f"feed.{ex}.max_books", g, L.feed.max_books, "int", books, 0, 1000, U.none, H.feed.max_books),
    ]


def _dex(ex, label, quote_usd, validate_usd, attempts, backoff, price_age=None):
    """Sizes and retry rules of one DEX adapter (a DexExchange subclass): they are the venue's rules and the user's choice, so they are settings."""
    g, h = G.dex.fill(label=label), lambda t: t.fill(label=label)
    return [
        _s(f"dex.{ex}.quote_usd", g, L.dex.quote_usd, "float", quote_usd, 10, 1000000, U.usd, h(H.dex.quote_usd)),
        _s(f"dex.{ex}.validate_usd", g, L.dex.validate_usd, "float", validate_usd, 1, 1000000, U.usd, h(H.dex.validate_usd)),
        _s(f"dex.{ex}.gas_usd", g, L.dex.gas_usd, "float", 0.0, 0, 1000, U.usd, h(H.dex.gas_usd)),
        _s(f"dex.{ex}.max_quote_age_s", g, L.dex.max_quote_age_s, "int", 0, 0, 86400, U.second, h(H.dex.max_quote_age_s)),
        *([_s(f"dex.{ex}.price_max_age_s", g, L.dex.price_max_age_s, "int", price_age, 5, 86400, U.second, h(H.dex.price_max_age_s))] if price_age else []),
        _s(f"dex.{ex}.max_attempts", g, L.dex.max_attempts, "int", attempts, 1, 10, U.none, H.dex.max_attempts),
        _s(f"dex.{ex}.retry_backoff_s", g, L.dex.retry_backoff_s, "float", backoff, 0, 30, U.second, H.dex.retry_backoff_s),
    ]


def _sched(ex, label, rps, concurrent):
    """How hard the collector may call one exchange's REST API. Limits belong to the exchange (read its API docs), so they are settings."""
    g, h = G.scheduler.fill(label=label), lambda t: t.fill(label=label)
    return [
        _s(f"sched.{ex}.rps", g, L.sched.rps, "float", rps, 0.1, 10000, U.perSecond, h(H.sched.rps)),
        _s(f"sched.{ex}.concurrent", g, L.sched.concurrent, "int", concurrent, 1, 64, U.none, h(H.sched.concurrent)),
    ]


SETTINGS = [
    _s("collector.enabled", G.collector, L.collector.enabled, "bool", False, help=H.collector.enabled),
    _s("collector.workers", G.collector, L.collector.workers, "int", 1, 1, 16, U.threads, H.collector.workers),
    _s("collector.interval_s", G.collector, L.collector.interval_s, "int", 10, 5, 3600, U.second, H.collector.interval_s),
    _s("collector.max_quote_age_s", G.collector, L.collector.max_quote_age_s, "int", 30, 0, 86400, U.second, H.collector.max_quote_age_s),
    _s("collector.history_days", G.collector, L.collector.history_days, "int", 7, 1, 90, U.days, H.collector.history_days),
    _s("collector.prune_every_s", G.collector, L.collector.prune_every_s, "int", 600, 60, 86400, U.second, H.collector.prune_every_s),
    _s("ui.live_ticks_max", G.frontend, L.ui.live_ticks_max, "int", 600, 50, 5000, U.points, H.ui.live_ticks_max),
    _s("ws.recheck_s", G.liveUpdates, L.ws.recheck_s, "int", 30, 5, 600, U.second, H.ws.recheck_s),
    _s("ws.send_timeout_s", G.liveUpdates, L.ws.send_timeout_s, "int", 10, 1, 300, U.second, H.ws.send_timeout_s),
    _s("book.ttl_orderbook_s", G.liveBooks, L.book.ttl_orderbook_s, "float", 2.0, 0, 60, U.second, H.book.ttl_orderbook_s),
    _s("book.max_depth", G.liveBooks, L.book.max_depth, "int", 50, 1, 200, U.levels, H.book.max_depth),
    _s("book.cache_entries", G.liveBooks, L.book.cache_entries, "int", 200, 10, 10000, U.entries, H.book.cache_entries),
    _s("history.max_minutes", G.history, L.history.max_minutes, "int", 10080, 10, 525600, U.minute, H.history.max_minutes),
    _s("history.default_points", G.history, L.history.default_points, "int", 600, 20, 20000, U.points, H.history.default_points),
    _s("history.max_points", G.history, L.history.max_points, "int", 2000, 100, 20000, U.points, H.history.max_points),
    _s("reports.max_windows", G.reports, L.reports.max_windows, "int", 100, 10, 5000, U.windows, H.reports.max_windows),
    _s("auth.password_min_len", G.authentication, L.auth.password_min_len, "int", 10, 6, 128, U.characters, H.auth.password_min_len),
    _s("auth.session_idle_h", G.authentication, L.auth.session_idle_h, "float", 12.0, 0.1, 720, U.hour, H.auth.session_idle_h),
    _s("auth.session_max_days", G.authentication, L.auth.session_max_days, "float", 14.0, 0.01, 365, U.days, H.auth.session_max_days),
    _s("auth.max_failures", G.authentication, L.auth.max_failures, "int", 5, 1, 100, U.none, H.auth.max_failures),
    _s("auth.lockout_window_s", G.authentication, L.auth.lockout_window_s, "int", 900, 10, 86400, U.second, H.auth.lockout_window_s),
    _s("fee.default_dex_bps", G.defaultFees, L.fee.default_dex_bps, "float", 0.0, 0, 1000, U.bps, H.fee.default_dex_bps),
    _s("fee.default_spot_bps", G.defaultFees, L.fee.default_spot_bps, "float", 10.0, 0, 1000, U.bps, H.fee.default_spot_bps),
    _s("fee.default_perp_bps", G.defaultFees, L.fee.default_perp_bps, "float", 5.5, 0, 1000, U.bps, H.fee.default_perp_bps),
    _s("tri.max_rows", G.triangular, L.tri.max_rows, "int", 20, 1, 200, U.none, H.tri.max_rows),
    _s("tri.max_triangles", G.triangular, L.tri.max_triangles, "int", 50000, 100, 1000000, U.none, H.tri.max_triangles),
    _s("db.max_connections", G.database, L.db.max_connections, "int", 20, 1, 500, U.none, H.db.max_connections),
    _s("http.timeout_s", G.http, L.http.timeout_s, "int", 15, 2, 120, U.second, H.http.timeout_s),
    _s("http.max_attempts", G.http, L.http.max_attempts, "int", 4, 1, 10, U.none, H.http.max_attempts),
    _s("http.backoff_s", G.http, L.http.backoff_s, "float", 2.0, 0, 30, U.second, H.http.backoff_s),
    _s("feed.enabled", G.liveFeeds, L.feed.enabled, "bool", False, help=H.feed.enabled),
    _s("feed.stale_s", G.liveFeeds, L.feed.stale_s, "int", 30, 5, 3600, U.second, H.feed.stale_s),
    _s("feed.reconnect_min_s", G.liveFeeds, L.feed.reconnect_min_s, "float", 1.0, 0.1, 60, U.second, H.feed.reconnect_min_s),
    _s("feed.reconnect_max_s", G.liveFeeds, L.feed.reconnect_max_s, "float", 60.0, 1, 3600, U.second, H.feed.reconnect_max_s),
    _s("feed.book_idle_s", G.liveFeeds, L.feed.book_idle_s, "int", 10, 2, 600, U.second, H.feed.book_idle_s),
    _s("ws.push_hz", G.liveUpdates, L.ws.push_hz, "int", 4, 1, 20, U.perSecond, H.ws.push_hz),
] + _feed("bybit", "Bybit", 500, 10, 0.1, 20, 0, 200, 10) + _feed("binance", "Binance", 1000, 100, 0.25, 20, 86000, 200, 10) \
  + _sched("bybit", "Bybit", 20, 4) + _sched("binance", "Binance", 20, 4) + _sched("jupiter", "Jupiter", 1.5, 2) + _dex("jupiter", "Jupiter", 500.0, 100.0, 3, 1.0) \
  + _sched("raydium", "Raydium", 2, 2) + _dex("raydium", "Raydium", 500.0, 100.0, 3, 1.0, price_age=60) \
  + _sched("kyberswap", "KyberSwap", 1.5, 2) + _dex("kyberswap", "KyberSwap", 500.0, 100.0, 3, 1.0) \
  + _sched("velora", "Velora", 1.5, 2) + _dex("velora", "Velora", 500.0, 100.0, 3, 1.0) \
  + _sched("openocean", "OpenOcean", 0.5, 2) + _dex("openocean", "OpenOcean", 500.0, 100.0, 3, 1.0)
BY_KEY = {s.key: s for s in SETTINGS}
