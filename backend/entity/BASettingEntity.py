"""Registry of every tweakable setting: key, group, type, default and allowed range. The database (table `settings`) stores only the
values the admin changed; everything else uses the default here. Add a setting = add a line here (no migration needed).
Every text (group, label, unit, help) comes from common/constants/BASettingsTextConstants.py, keyed by the setting key path."""
from dataclasses import dataclass
from ..common.constants.BAErrorsConstants import BAErrorsConstants
from ..common.constants.BASettingsTextConstants import BASettingsTextConstants

from ..common.dependencies.errors import BABadRequestError
from ..common.constants.BASettingKeyConstants import BASettingKeyConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.constants.BAVocabularyConstants import BAVocabularyConstants
from ..common.logger.BALogLevel import BALogLevel


@dataclass(frozen=True)
class Setting:
    key: str
    group: str
    label: str
    type: str               # 'int' | 'float' | 'bool'
    default: object
    min: float | None = None
    max: float | None = None
    unit: str = BAPatternConstants.EMPTY
    help: str = BAPatternConstants.EMPTY
    choices: tuple = ()      # type 'choice' only: the allowed values, lower-case (the UI capitalises them)

    def parse(self, raw):
        """Text/number from the API or the database -> typed value, or ValueError naming the key."""
        k = self.key
        if self.type == BAVocabularyConstants.TYPE_BOOL:
            if isinstance(raw, bool): return raw
            if str(raw).strip().lower() in (BAPatternConstants.ONE, BAVocabularyConstants.TRUE_WORD, BAVocabularyConstants.YES_WORD, BAVocabularyConstants.ON_WORD): return True
            if str(raw).strip().lower() in (BAPatternConstants.ZERO, BAVocabularyConstants.FALSE_WORD, BAVocabularyConstants.NO_WORD, BAVocabularyConstants.OFF_WORD): return False
            raise BABadRequestError(BAErrorsConstants.errors.setting.notBool, key=k)
        if self.type == BAVocabularyConstants.TYPE_CHOICE:
            text = str(raw).strip().lower()
            if text not in self.choices: raise BABadRequestError(BAErrorsConstants.errors.setting.notChoice, key=k, choices=BAPatternConstants.COMMA_SPACE.join(self.choices))
            return text
        try:
            if isinstance(raw, bool): raise ValueError
            f = float(raw)
            if f != f or f in (float(BAPatternConstants.INFINITY), float(BAPatternConstants.NEGATIVE_INFINITY)): raise ValueError
            if self.type == BAVocabularyConstants.TYPE_INT:
                if f != int(f): raise ValueError
                v = int(f)
            else: v = f
        except (TypeError, ValueError):
            raise BABadRequestError(BAErrorsConstants.errors.setting.notNumber, key=k, kind=BASettingsTextConstants.settings.kind.int if self.type == BAVocabularyConstants.TYPE_INT else BASettingsTextConstants.settings.kind.float)
        if (self.min is not None and v < self.min) or (self.max is not None and v > self.max):
            raise BABadRequestError(BAErrorsConstants.errors.setting.outOfRange, key=k, min=f'{self.min:g}', max=f'{self.max:g}')
        return v

    def dump(self, v):
        """Typed value -> the text stored in the database."""
        if self.type == BAVocabularyConstants.TYPE_BOOL: return BAPatternConstants.ONE if v else BAPatternConstants.ZERO
        if self.type == BAVocabularyConstants.TYPE_CHOICE: return v
        return repr(v)

    def public(self, v):
        """Typed value -> what the API returns (the value itself)."""
        return v


G, L, H, U = BASettingsTextConstants.settings.group, BASettingsTextConstants.settings.label, BASettingsTextConstants.settings.help, BASettingsTextConstants.settings.unit


def _s(*a, **k): return Setting(*a, **k)


def _dex(ex, label, quote_usd, validate_usd, attempts, backoff, price_age=None):
    """Sizes and retry rules of one DEX adapter (a DexExchange subclass): they are the venue's rules and the user's choice, so they are settings."""
    g, h = G.dex.fill(label=label), lambda t: t.fill(label=label)
    return [
        _s(BASettingKeyConstants.DEX_QUOTE_USD.format(exchange=ex), g, L.dex.quote_usd, BAVocabularyConstants.TYPE_FLOAT, quote_usd, 10, 1000000, U.usd, h(H.dex.quote_usd)),
        _s(BASettingKeyConstants.DEX_VALIDATE_USD.format(exchange=ex), g, L.dex.validate_usd, BAVocabularyConstants.TYPE_FLOAT, validate_usd, 1, 1000000, U.usd, h(H.dex.validate_usd)),
        _s(BASettingKeyConstants.DEX_GAS_USD.format(exchange=ex), g, L.dex.gas_usd, BAVocabularyConstants.TYPE_FLOAT, 0.0, 0, 1000, U.usd, h(H.dex.gas_usd)),
        _s(BASettingKeyConstants.DEX_MAX_QUOTE_AGE_S.format(exchange=ex), g, L.dex.max_quote_age_s, BAVocabularyConstants.TYPE_INT, 0, 0, 86400, U.second, h(H.dex.max_quote_age_s)),
        *([_s(BASettingKeyConstants.DEX_PRICE_MAX_AGE_S.format(exchange=ex), g, L.dex.price_max_age_s, BAVocabularyConstants.TYPE_INT, price_age, 5, 86400, U.second, h(H.dex.price_max_age_s))] if price_age else []),
        _s(BASettingKeyConstants.DEX_MAX_ATTEMPTS.format(exchange=ex), g, L.dex.max_attempts, BAVocabularyConstants.TYPE_INT, attempts, 1, 10, U.none, H.dex.max_attempts),
        _s(BASettingKeyConstants.DEX_RETRY_BACKOFF_S.format(exchange=ex), g, L.dex.retry_backoff_s, BAVocabularyConstants.TYPE_FLOAT, backoff, 0, 30, U.second, H.dex.retry_backoff_s),
    ]


def _sched(ex, label, rps, concurrent):
    """How hard the collector may call one exchange's REST API. Limits belong to the exchange (read its API docs), so they are settings."""
    g, h = G.scheduler.fill(label=label), lambda t: t.fill(label=label)
    return [
        _s(BASettingKeyConstants.SCHED_RPS.format(exchange=ex), g, L.sched.rps, BAVocabularyConstants.TYPE_FLOAT, rps, 0.1, 10000, U.perSecond, h(H.sched.rps)),
        _s(BASettingKeyConstants.SCHED_CONCURRENT.format(exchange=ex), g, L.sched.concurrent, BAVocabularyConstants.TYPE_INT, concurrent, 1, 64, U.none, h(H.sched.concurrent)),
    ]


SETTINGS = [
    _s(BASettingKeyConstants.COLLECTOR_ENABLED, G.collector, L.collector.enabled, BAVocabularyConstants.TYPE_BOOL, False, help=H.collector.enabled),
    _s(BASettingKeyConstants.COLLECTOR_WORKERS, G.collector, L.collector.workers, BAVocabularyConstants.TYPE_INT, 1, 1, 16, U.threads, H.collector.workers),
    _s(BASettingKeyConstants.COLLECTOR_INTERVAL_S, G.collector, L.collector.interval_s, BAVocabularyConstants.TYPE_INT, 10, 5, 3600, U.second, H.collector.interval_s),
    _s(BASettingKeyConstants.COLLECTOR_MAX_QUOTE_AGE_S, G.collector, L.collector.max_quote_age_s, BAVocabularyConstants.TYPE_INT, 30, 0, 86400, U.second, H.collector.max_quote_age_s),
    _s(BASettingKeyConstants.COLLECTOR_HISTORY_DAYS, G.collector, L.collector.history_days, BAVocabularyConstants.TYPE_INT, 7, 1, 90, U.days, H.collector.history_days),
    _s(BASettingKeyConstants.COLLECTOR_PRUNE_EVERY_S, G.collector, L.collector.prune_every_s, BAVocabularyConstants.TYPE_INT, 600, 60, 86400, U.second, H.collector.prune_every_s),
    _s(BASettingKeyConstants.UI_LIVE_TICKS_MAX, G.frontend, L.ui.live_ticks_max, BAVocabularyConstants.TYPE_INT, 600, 50, 5000, U.points, H.ui.live_ticks_max),
    _s(BASettingKeyConstants.WS_RECHECK_S, G.liveUpdates, L.ws.recheck_s, BAVocabularyConstants.TYPE_INT, 30, 5, 600, U.second, H.ws.recheck_s),
    _s(BASettingKeyConstants.WS_SEND_TIMEOUT_S, G.liveUpdates, L.ws.send_timeout_s, BAVocabularyConstants.TYPE_INT, 10, 1, 300, U.second, H.ws.send_timeout_s),
    _s(BASettingKeyConstants.BOOK_MAX_DEPTH, G.liveBooks, L.book.max_depth, BAVocabularyConstants.TYPE_INT, 50, 1, 200, U.levels, H.book.max_depth),
    _s(BASettingKeyConstants.HISTORY_MAX_MINUTES, G.history, L.history.max_minutes, BAVocabularyConstants.TYPE_INT, 10080, 10, 525600, U.minute, H.history.max_minutes),
    _s(BASettingKeyConstants.HISTORY_DEFAULT_POINTS, G.history, L.history.default_points, BAVocabularyConstants.TYPE_INT, 600, 20, 20000, U.points, H.history.default_points),
    _s(BASettingKeyConstants.HISTORY_MAX_POINTS, G.history, L.history.max_points, BAVocabularyConstants.TYPE_INT, 2000, 100, 20000, U.points, H.history.max_points),
    _s(BASettingKeyConstants.REPORTS_MAX_WINDOWS, G.reports, L.reports.max_windows, BAVocabularyConstants.TYPE_INT, 100, 10, 5000, U.windows, H.reports.max_windows),
    _s(BASettingKeyConstants.AUTH_PASSWORD_MIN_LEN, G.authentication, L.auth.password_min_len, BAVocabularyConstants.TYPE_INT, 10, 6, 128, U.characters, H.auth.password_min_len),
    _s(BASettingKeyConstants.AUTH_SESSION_IDLE_H, G.authentication, L.auth.session_idle_h, BAVocabularyConstants.TYPE_FLOAT, 12.0, 0.1, 720, U.hour, H.auth.session_idle_h),
    _s(BASettingKeyConstants.AUTH_SESSION_MAX_DAYS, G.authentication, L.auth.session_max_days, BAVocabularyConstants.TYPE_FLOAT, 14.0, 0.01, 365, U.days, H.auth.session_max_days),
    _s(BASettingKeyConstants.AUTH_MAX_FAILURES, G.authentication, L.auth.max_failures, BAVocabularyConstants.TYPE_INT, 5, 1, 100, U.none, H.auth.max_failures),
    _s(BASettingKeyConstants.AUTH_LOCKOUT_WINDOW_S, G.authentication, L.auth.lockout_window_s, BAVocabularyConstants.TYPE_INT, 900, 10, 86400, U.second, H.auth.lockout_window_s),
    _s(BASettingKeyConstants.FEE_DEFAULT_DEX_BPS, G.defaultFees, L.fee.default_dex_bps, BAVocabularyConstants.TYPE_FLOAT, 0.0, 0, 1000, U.bps, H.fee.default_dex_bps),
    _s(BASettingKeyConstants.FEE_DEFAULT_SPOT_BPS, G.defaultFees, L.fee.default_spot_bps, BAVocabularyConstants.TYPE_FLOAT, 10.0, 0, 1000, U.bps, H.fee.default_spot_bps),
    _s(BASettingKeyConstants.FEE_DEFAULT_PERP_BPS, G.defaultFees, L.fee.default_perp_bps, BAVocabularyConstants.TYPE_FLOAT, 5.5, 0, 1000, U.bps, H.fee.default_perp_bps),
    _s(BASettingKeyConstants.TRI_MAX_ROWS, G.triangular, L.tri.max_rows, BAVocabularyConstants.TYPE_INT, 20, 1, 200, U.none, H.tri.max_rows),
    _s(BASettingKeyConstants.TRI_MAX_TRIANGLES, G.triangular, L.tri.max_triangles, BAVocabularyConstants.TYPE_INT, 50000, 100, 1000000, U.none, H.tri.max_triangles),
    _s(BASettingKeyConstants.DB_MAX_CONNECTIONS, G.database, L.db.max_connections, BAVocabularyConstants.TYPE_INT, 20, 1, 500, U.none, H.db.max_connections),
    _s(BASettingKeyConstants.HTTP_TIMEOUT_S, G.http, L.http.timeout_s, BAVocabularyConstants.TYPE_INT, 15, 2, 120, U.second, H.http.timeout_s),
    _s(BASettingKeyConstants.HTTP_MAX_ATTEMPTS, G.http, L.http.max_attempts, BAVocabularyConstants.TYPE_INT, 4, 1, 10, U.none, H.http.max_attempts),
    _s(BASettingKeyConstants.HTTP_BACKOFF_S, G.http, L.http.backoff_s, BAVocabularyConstants.TYPE_FLOAT, 2.0, 0, 30, U.second, H.http.backoff_s),
    _s(BASettingKeyConstants.WS_PUSH_HZ, G.liveUpdates, L.ws.push_hz, BAVocabularyConstants.TYPE_INT, 4, 1, 20, U.perSecond, H.ws.push_hz),
    _s(BASettingKeyConstants.LOG_ENABLED, G.log, L.log.enabled, BAVocabularyConstants.TYPE_BOOL, True, help=H.log.enabled),
    _s(BASettingKeyConstants.LOG_LEVEL, G.log, L.log.level, BAVocabularyConstants.TYPE_CHOICE, BALogLevel.INFO.name.lower(), choices=BALogLevel.choices(), help=H.log.level),
    _s(BASettingKeyConstants.LOG_RETAIN_DAYS, G.log, L.log.retain_days, BAVocabularyConstants.TYPE_INT, 7, 1, 365, U.days, H.log.retain_days),
] + _sched(BAVocabularyConstants.BYBIT, BAFieldConstants.BYBIT, 20, 4) + _sched(BAVocabularyConstants.BINANCE, BAFieldConstants.BINANCE, 20, 4) + _sched(BAVocabularyConstants.LBANK, BAFieldConstants.LBANK, 4.0, 2) + _sched(BAVocabularyConstants.MEXC, BAFieldConstants.MEXC, 2.0, 2) + _sched(BAVocabularyConstants.JUPITER, BAFieldConstants.JUPITER, 1.5, 2) + _dex(BAVocabularyConstants.JUPITER, BAFieldConstants.JUPITER, 500.0, 100.0, 3, 1.0)
BY_KEY = {s.key: s for s in SETTINGS}
