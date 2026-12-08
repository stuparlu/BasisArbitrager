"""Every backend text, grouped by category. Code reads them by property (`T.errors.auth.notLoggedIn`), never as a literal.
A text may have `{name}` placeholders; raise an error with `raise BadRequest(T.errors.exchanges.exists, name=name)` (util/errors.py): the HTTP answer carries the
KEY and the parameters, and the frontend prints its own text for that key (frontend/js/strings.js, category `errors`, same key path).
The text kept here is used in logs and as the plain `detail` of the answer.
Categories: errors (API answers), common (words and formats several modules share), settings (group, label, unit, help of every setting),
log (log lines and the migrate command's output), feeds (why a switched-on exchange is not streaming), ws (close reasons of a live socket),
accountCheck (result of an account connection test). Not texts: SQL, table/column names, setting keys, stream topics, date formats, exchange
names, constraint names - identifiers and data, not sentences. Spec: docs/backend/plan.md, step 3."""
import re
from typing import Any


class Msg(str):
    """A text that knows its key (`errors.auth.notLoggedIn`)."""
    key: str

    def __new__(cls, text, key):
        o = super().__new__(cls, text); o.key = key
        return o

    def fill(self, **params):
        """'{n} rows' + n=3 -> '3 rows'. A placeholder without a value stays visible as written."""
        return re.sub(r"\{(\w+)\}", lambda m: str(params[m.group(1)]) if m.group(1) in params else m.group(0), str(self))


class Group:
    """Read-only namespace built from a nested dict: dict -> Group, str -> Msg."""
    def __init__(self, path, tree):
        for k, v in tree.items():
            p = f"{path}.{k}" if path else k
            object.__setattr__(self, k, Group(p, v) if isinstance(v, dict) else Msg(v, p))

    def __setattr__(self, k, v): raise AttributeError("texts are constants")

    def __getattr__(self, k: str) -> Any:             # typing only: a missing key still fails at import
        raise AttributeError(f"no text: {k}")


def leaves(tree, path=""):
    """[(key, text)] of a nested dict, for tests and for the parity check with the frontend."""
    for k, v in tree.items():
        p = f"{path}.{k}" if path else k
        if isinstance(v, dict): yield from leaves(v, p)
        else: yield p, v


TEXTS = {
    "errors": {
        "auth": {
            "notLoggedIn": "not logged in",
            "passwordChange": "password change required",
            "adminOnly": "administrator only",
            "invalidCredentials": "invalid credentials",
            "throttled": "too many failed logins, try again later",
            "passwordShort": "password must have at least {n} characters",
            "passwordLong": "password is too long",
            "emailInvalid": "email is not a valid address",
            "currentPasswordWrong": "the current password is wrong",
            "passwordSame": "the new password must differ from the current one",
        },
        "db": {
            "duplicate": "duplicate: {constraint}",
            "duplicateUnnamed": "duplicate value",
            "invalid": "invalid value: {constraint}",
            "reference": "references a row that does not exist",
            "other": "{message}",
        },
        "access": {
            "ownDataOnly": "you can only use your own data",
        },
        "accounts": {
            "noCredentials": "no credentials given",
            "emptyValue": "value for '{key}' is empty",
            "notFound": "account not found or disabled",
            "exists": "this user already has an account with that label on that exchange",
            "duplicateLabel": "duplicate account label",
            "noCredential": "account {id} has no credential '{key}'",
        },
        "binance": {
            "spotOnly": "binance supports spot markets only",
            "marketsSpotOnly": "binance markets are 'spot' only",
            "noSymbol": "Binance has no spot symbol {symbol}",
        },
        "books": {
            "noQuote": "no quote is stored for this market yet: the collector fetches it only while the market is on a watchlist and the collector is on",
            "noFetcher": "no order-book fetcher for exchange '{exchange}' yet - add an adapter in backend/engine/exchanges/",
            "marketNotFound": "market {mid} not found",
            "marketGone": "market no longer exists",
            "emptyBook": "{venue} sent an empty order book",
            "symbolMissing": "{venue} sends no quote for {symbol}",
            "fetchFailed": "{message}",
        },
        "bybit": {
            "marketTypes": "bybit markets are 'spot' or 'perp'",
            "noSymbol": "Bybit has no {market_type} symbol {symbol}",
        },
        "common": {
            "notFound": "{what} {id} not found",
            "what": {
                "user": "user",
                "pair": "pair",
                "exchange": "exchange",
                "market": "market",
                "account": "account",
                "token": "token",
                "watch": "watch",
                "report": "report",
                "username": "username",
                "email": "email",
                "label": "label",
                "base": "base",
                "quote": "quote",
                "marketSymbol": "market_symbol",
                "address": "address",
                "credentialKey": "credential key",
                "apiBase": "api_base",
                "name": "name",
                "dexMarket": "dex market",
                "userId": "user_id",
                "marketId": "market_id",
                "depth": "depth",
                "minNetBps": "min_net_bps",
            },
        },
        "dashboard": {
            "userNotFound": "user {user_id} not found",
        },
        "database": {
            "lineTooLong": "damaged backup: a line is too long",
            "notGzip": "this is not a basisarbitrager backup (it is not a valid .gz file)",
            "lineNotJson": "damaged backup: a line is not valid JSON",
            "unsupportedFormat": "this is not a basisarbitrager backup of a supported format",
            "schemaMismatch": "the backup has schema {backup} but this database is at {mine}: load it into a backend of the same version",
            "dataAfterEnd": "damaged backup: data after the end marker",
            "countsMismatch": "damaged backup: row counts do not match",
            "empty": "the backup file is empty",
            "incomplete": "the backup is incomplete (no end marker): nothing was changed",
            "doesNotFit": "the backup does not fit this database, nothing was changed: {message}",
            "unexpectedTable": "unexpected table or column in the backup: {table}",
            "rowWidth": "damaged backup: a row of {table} has the wrong number of values",
        },
        "dex": {
            "noSwapRoute": "no swap route",
            "noUsdValue": "{name} gave no USD value for the tokens",
            "noUsdPrice": "{name} has no USD price for token {token}",
            "marketNoTokens": "this market has no tokens (add it again with its two tokens)",
            "noOrderBook": "{name} is a DEX: it has no live order book",
            "dexMarketsOnly": "{name} only has dex markets",
            "needsTokens": "a {name} market needs its base and quote token",
            "cannotQuote": "{name} knows these tokens but cannot quote them ({reason})",
            "noRouteAtSize": "{name} has no swap route for that pair at this size (too illiquid to quote)",
        },
        "evm": {
            "unknownChain": "{name} has no chain '{chain}' (known: {known})",
        },
        "exchange": {
            "cannotLookUpTokens": "'{name}' cannot look up tokens",
        },
        "exchanges": {
            "notFound": "exchange {id} not found",
            "chainRequired": "a dex needs its chain (solana, ethereum, ...)",
            "chainOnlyDex": "only a dex has a chain",
            "chainUnsupported": "{name} cannot quote chain '{chain}' (it supports: {chains})",
            "badName": "name must be 1-32 chars: a-z, 0-9, '-' or '_'",
            "noStream": "exchange '{name}' has no websocket feed (no adapter that streams)",
            "exists": "exchange '{name}' already exists",
        },
        "gate": {
            "poolExhausted": "all {limit} database connections are in use",
        },
        "graph": {
            "tokenKey": "a token key needs chain and address, and no symbol",
            "assetKey": "an asset key needs a symbol",
            "emptyPath": "an empty path",
            "notConnected": "the path is not connected: {a} -> {b}",
            "notClosed": "the path does not close: {a} .. {b}",
            "noRate": "edge {a}->{b} at {venue} has no positive rate",
        },
        "history": {
            "needBothOrMinutes": "give both from_ts and to_ts, or minutes",
            "watchNotFound": "watch {watch_id} not found",
            "windowOrder": "the window must end after it starts",
        },
        "jupiter": {
            "unknownToken": "Jupiter does not know that token address",
        },
        "kyberswap": {
            "unknownToken": "KyberSwap does not know that token address",
        },
        "live": {
            "wholeNumber": "{what} must be a whole number",
            "unknownTopic": "unknown topic: {topic}",
            "marketNotFound": "market {mid} not found",
            "tooLong": "message too long",
            "notJson": "message is not JSON",
            "needOp": "message needs an op",
        },
        "migrations": {
            "badName": "bad migration name '{name}' (expected 0001_description.sql)",
            "duplicateNumber": "duplicate migration number in {folder}",
        },
        "openocean": {
            "unlistedToken": "OpenOcean does not list that token address",
        },
        "pairs": {
            "marketType": "market_type must be one of {types}",
            "exchangeDisabled": "exchange '{name}' is disabled",
            "noAdapter": "no fetcher/validator for exchange '{name}' yet - add an adapter in backend/engine/exchanges/",
            "tokensDexOnly": "tokens belong to a dex market only",
            "validateFailed": "could not validate {name} {market}: {type}: {message}",
            "dexNoSymbol": "a dex market is named by its two tokens, not by a symbol",
            "notDex": "exchange '{name}' is not a dex (it has no chain)",
            "tokenRequired": "{key} is required for a dex market",
            "tokenDisabled": "token {symbol} is disabled",
            "tokenChain": "token {symbol} is on {chain}, exchange '{name}' is on {exchangeChain}",
            "sameTokens": "base and quote token must differ",
            "sameSymbols": "base and quote must differ",
            "notFound": "pair {id} not found",
        },
        "raydium": {
            "unknownToken": "Raydium does not know that token address",
            "priceRefused": "Raydium refused the price request",
        },
        "reports": {
            "needBothOrMinutes": "give both from_ts and to_ts, or minutes",
            "periodOrder": "the period must end after it starts",
            "periodRange": "the period must be between 1 minute and {days} days: price history is kept {days} days (change it in Admin > Settings)",
            "userNotFound": "user {user_id} not found",
            "minNetBpsRange": "min_net_bps must be between -1000 and 100000",
            "noQuotes": "no stored quotes in that period for this user's watchlist (history is kept {days} days, and only for pairs on a watchlist while the collector runs)",
            "reportNotFound": "report {rid} not found",
        },
        "setting": {
            "notBool": "{key} must be true or false",
            "notNumber": "{key} must be {kind}",
            "outOfRange": "{key} must be between {min} and {max}",
        },
        "settings": {
            "valuesShape": "values must be a non-empty object {shape}",
            "unknownSetting": "unknown setting: {key}",
        },
        "tokens": {
            "notFound": "token {id} not found",
            "exchangeNotDex": "exchange {id} is not an enabled DEX with an adapter on chain '{chain}'",
            "noDex": "no enabled DEX with an adapter on chain '{chain}': add one on Admin > Exchanges first",
            "severalDexes": "several DEXes are on chain '{chain}' ({names}): say which one looks the token up",
            "badAddress": "'{address}' is not a valid token address on {chain}",
            "lookupFailed": "could not look up the token at {name}: {type}: {message}",
            "nothingToChange": "nothing to change",
            "exists": "that token ({chain}) is already added",
        },
        "triangular": {
            "numberRange": "{what} must be a number between {lo} and {hi}",
            "exchangeNotFound": "exchange {exchange_id} not found",
            "needCex": "triangles on one exchange need a centralised exchange (DEX cycles are on the dashboard already)",
            "watchNotFound": "triangular watch {tid} not found",
            "minutesRange": "minutes must be between 1 and {top}",
            "needThreeMarkets": "a triangle needs exactly three different markets",
            "marketNotFound": "market {mid} not found",
            "needSpot": "triangular legs must be spot markets",
            "oneExchange": "the three markets must be on the same exchange",
            "notLoop": "the three markets must form one closed loop of three assets",
        },
        "users": {
            "notFound": "user {id} not found",
            "lastAdmin": "there must be at least one active administrator",
            "emailTaken": "e-mail '{email}' is already used",
            "usernameTaken": "user '{username}' already exists",
        },
        "validation": {
            "required": "{what} is required",
            "tooLong": "{what} is too long",
            "apiBase": "api_base must start with http:// or https://",
            "chain": "chain must be 2-20 chars: a-z, 0-9, '-' or '_' (solana, ethereum, ...)",
            "kind": "kind must be 'cex' or 'dex'",
            "exchangeIds": "exchange_ids must be a non-empty list of exchange ids",
        },
        "velora": {
            "unlistedToken": "Velora does not list that token address",
        },
        "watchlist": {
            "badExchanges": "exchange_ids must be exchanges where the pair has a market",
        },
        "ws": {
            "unknownOp": "unknown op: {op}",
        },
    },
    "common": {
        "route": {"buySell": "buy {buy} → sell {sell}"},
        "shape": {"keyValue": "{key: value}"},
        "report": {"defaultName": "Report {time}"},
    },
    "settings": {
        "kind": {"int": "a whole number", "float": "a number"},
        "unit": {
            "none": "", "second": "s", "bps": "bps", "usd": "USD", "levels": "levels", "legs": "legs", "entries": "entries", "minute": "min",
            "points": "points", "windows": "windows", "characters": "characters", "hour": "h", "days": "days", "threads": "threads",
            "perSecond": "/s",
        },
        "group": {
            "feed": "Feed: {label}", "dex": "DEX: {label}", "scheduler": "Scheduler: {label}",
            "collector": "Collector", "frontend": "Frontend", "liveUpdates": "Live updates", "liveBooks": "Live books",
            "history": "History", "reports": "Reports", "authentication": "Authentication", "defaultFees": "Default taker fees",
            "triangular": "Triangular", "database": "Database", "http": "HTTP", "liveFeeds": "Live feeds",
        },
        "label": {
            "collector": {"enabled": "Collecting", "workers": "Runners", "interval_s": "Cycle interval", "max_quote_age_s": "Max quote age",
                          "history_days": "Keep history", "prune_every_s": "Prune every"},
            "ui": {"live_ticks_max": "Live chart ticks kept"},
            "ws": {"recheck_s": "Session re-check", "send_timeout_s": "Send timeout", "push_hz": "Pushes per second"},
            "book": {"ttl_orderbook_s": "Order-book cache", "max_depth": "Max order-book depth", "cache_entries": "Cache entries"},
            "history": {"max_minutes": "Max chart window", "default_points": "Default chart points", "max_points": "Max chart points"},
            "reports": {"max_windows": "Windows kept per pair"},
            "auth": {"password_min_len": "Minimum password length", "session_idle_h": "Idle session timeout",
                     "session_max_days": "Maximum session age", "max_failures": "Failed logins before lockout", "lockout_window_s": "Lockout window"},
            "fee": {"default_dex_bps": "DEX market", "default_spot_bps": "Spot market", "default_perp_bps": "Perp market"},
            "cycles": {"max_len": "Longest cycle", "max_rows": "Cycles shown"},
            "tri": {"max_rows": "Triangles shown per watch", "max_triangles": "Triangles per watch"},
            "db": {"max_connections": "Max connections"},
            "http": {"timeout_s": "Request timeout", "max_attempts": "Attempts on 429", "backoff_s": "Backoff step"},
            "feed": {"enabled": "Exchange websocket feeds", "stale_s": "Stale after", "reconnect_min_s": "Reconnect wait, first",
                     "reconnect_max_s": "Reconnect wait, longest", "book_idle_s": "Close idle live book after",
                     "max_streams": "Streams per connection", "subscribe_batch": "Topics per subscribe message",
                     "pause_s": "Pause between messages", "ping_s": "Ping every", "max_age_s": "Reconnect after",
                     "max_markets": "Max markets streamed", "max_books": "Max live books streamed"},
            "dex": {"quote_usd": "Quote size", "validate_usd": "Validation size", "gas_usd": "Network fee per swap",
                    "max_quote_age_s": "Max quote age", "price_max_age_s": "Token price refresh",
                    "max_attempts": "Attempts per quote", "retry_backoff_s": "Retry backoff step"},
            "sched": {"rps": "Requests per second", "concurrent": "Concurrent requests"},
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
                "push_hz": "At most this many dashboard updates per second are sent to the browsers while the feeds stream.",
            },
            "book": {
                "ttl_orderbook_s": "Several viewers share one upstream order-book call within this time.",
                "max_depth": "Upper limit of the depth parameter.",
                "cache_entries": "The live-book cache is emptied when it grows past this.",
            },
            "history": {
                "max_minutes": "Upper limit of the minutes parameter of history charts.",
                "default_points": "Points returned when a chart does not ask for a number.",
                "max_points": "Upper limit of the points parameter (downsampling keeps spikes).",
            },
            "reports": {"max_windows": "A report keeps the longest availability windows of each pair up to this number (the totals still count all of them)."},
            "auth": {
                "password_min_len": "Applies to new passwords (create user, set password, change password).",
                "session_idle_h": "A session unused for this long ends.",
                "session_max_days": "A session ends this long after login, however active.",
                "max_failures": "Failed logins per user name (or per address) inside the window before further attempts get 429.",
                "lockout_window_s": "Failures are counted over this period; a lockout ends when the old failures fall out of it.",
            },
            "fee": {"default_dex_bps": "Used when a market is added without a fee.", "default_spot_bps": "Used when a market is added without a fee.",
                    "default_perp_bps": "Used when a market is added without a fee."},
            "tri": {
                "max_rows": "How many of the best triangles at or above a triangular watch's level the dashboard lists.",
                "max_triangles": "Upper limit of the triangles looked at for one triangular watch (a guard against a huge watchlist on one exchange).",
            },
            "db": {"max_connections": "Most database connections the backend opens at the same time (request threads, collector runners and feeds share them); a thread that needs one waits for a free slot. Keep it below the PostgreSQL max_connections."},
            "http": {
                "timeout_s": "Timeout of every exchange API call.",
                "max_attempts": "Tries per GET when the exchange answers 429 (too many requests).",
                "backoff_s": "Wait after the n-th 429 is n times this.",
            },
            "feed": {
                "enabled": "Master switch: off closes every exchange websocket and the collector fetches quotes over REST. Each exchange also has its own switch (Admin > Exchanges) and the collector must be on.",
                "stale_s": "A streamed market that has had no message for this long is fetched over REST instead (a quiet market may need a higher value).",
                "reconnect_min_s": "Wait before the first reconnect try; it doubles after every failure.",
                "reconnect_max_s": "Upper limit of the reconnect wait.",
                "book_idle_s": "A live order book stream is closed this long after the last viewer left the Live market page.",
                "max_streams": "{label} allows this many topics on one connection; more are spread over extra connections.",
                "subscribe_batch": "Topics sent in one subscribe or unsubscribe message.",
                "pause_s": "Wait between two messages sent to the exchange (it limits incoming messages per second).",
                "ping_s": "Keep-alive period; a connection that does not answer is closed and reopened.",
                "max_age_s": "Open a fresh connection after this long, before the exchange cuts the old one (0 = never).",
                "max_markets": "Markets of this exchange that may stream (lowest market id first); the rest keep using REST. 0 = none.",
                "max_books": "Live market order books of this exchange that may stream at the same time (one connection each); the rest are fetched over REST. 0 = none.",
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
        },
    },
    "log": {
        "migration": {
            "applied": "applied migration %s",
            "edited": "migration %s was edited after it was applied",
            "usage": "usage: python -m backend.db.migrate [status|up]",
            "appliedList": "applied: %s",
            "nothingToDo": "nothing to do",
        },
        "feed": {"error": "feed %s: %s", "bookError": "book feed %s %s: %s", "planFailed": "feeds: plan failed"},
        "hub": {"refreshFailed": "hub refresh failed"},
        "bootstrap": {
            "passwordFromEnv": "BasisArbitrager: password of administrator '%s' set from ADMIN_PASSWORD; it must be changed at the first login",
            "firstStart": "BasisArbitrager: first start. Administrator '%s' has the one-time password: %s (change it at the first login; it is not shown again)",
        },
    },
    "feeds": {
        "reason": {"masterOff": "feeds master switch is off", "collectorOff": "collector is off", "exchangeDisabled": "exchange is disabled"},
        "msg": {"connectionEnded": "connection ended"},
    },
    "ws": {
        "close": {
            "originNotAllowed": "origin not allowed",
            "notLoggedIn": "not logged in",
            "passwordChange": "password change required",
            "sessionEnded": "session ended",
            "loggedOut": "logged out",
        },
    },
    "accountCheck": {
        "noTest": "no connection test for '{name}' yet",
        "needsCredentials": "needs credentials named api_key and api_secret",
        "bybitError": "Bybit error {code}: {message}",
        "connected": "connected ({mode}), equity {equity}",
        "mode": {"demo": "demo", "live": "live"},
    },
}
T = Group("", TEXTS)
