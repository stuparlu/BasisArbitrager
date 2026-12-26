"""Every route string: this backend's HTTP API (prefix + path per controller) and the endpoints of the exchanges it calls.

A path below a controller's class is relative to that controller's PREFIX (FastAPI joins them). Read a route as
`BARouteConstants.Watchlist.ITEM`, never as a literal. External classes are the third-party API paths, used by the
adapters in engine/exchange/.
"""


class BARouteConstants:
    """HTTP surface: ours (one class per controller) and the exchanges' (class External)."""

    class Authentication:
        PREFIX = "/api/auth"
        LOGIN = "/login"
        LOGOUT = "/logout"
        ME = "/me"
        PASSWORD = "/password"

    class System:
        PREFIX = "/api"
        INFO = "/info"
        HEALTH = "/health"

    class Collector:
        PREFIX = "/api"
        STATE = "/state"
        SWITCH = "/collector"
        REFRESH = "/refresh"

    class Watchlist:
        PREFIX = "/api"
        LIST = "/watchlist"
        CREATE = "/watchlist"
        ITEM = "/watchlist/{wid}"
        DASHBOARD = "/dashboard"
        HISTORY = "/history"

    class Triangular:
        PREFIX = "/api/triangular"
        LIST = ""
        EXCHANGES = "/exchanges"
        CREATE = ""
        HISTORY = "/{tid}/history"
        DETAIL = "/{tid}"

    class Events:
        PREFIX = "/api/events"
        LIST = ""
        SEEN = "/seen"

    class Accounts:
        PREFIX = "/api/accounts"
        LIST = ""
        CREATE = ""
        DETAIL = "/{aid}"
        CREDENTIALS = "/{aid}/credentials"
        CREDENTIAL = "/{aid}/credentials/{key}"
        TEST = "/{aid}/test"

    class Reports:
        PREFIX = "/api/reports"
        LIST = ""
        CREATE = ""
        DETAIL = "/{rid}"

    class Exchanges:
        PREFIX = "/api/exchanges"
        LIST = ""
        CREATE = ""
        DETAIL = "/{eid}"

    class Tokens:
        PREFIX = "/api/tokens"
        LIST = ""
        CREATE = ""
        DETAIL = "/{tid}"

    class Pairs:
        PREFIX = "/api/pairs"
        LIST = ""
        CREATE = ""
        DETAIL = "/{pid}"
        MARKETS = "/{pid}/markets"

    class Markets:
        PREFIX = "/api/markets"
        DETAIL = "/{mid}"
        HISTORY = "/{mid}/history"
        BOOK = "/{mid}/book"

    class Settings:
        PREFIX = "/api/settings"
        LIST = ""
        UPDATE = ""
        RESET = "/{key}"

    class Users:
        PREFIX = "/api/users"
        LIST = ""
        CREATE = ""
        DETAIL = "/{uid}"
        PASSWORD = "/{uid}/password"

    class Database:
        PREFIX = "/api/database"
        LIST = ""
        CLEANUP = "/cleanup"
        BACKUP = "/backup"
        LOAD = "/load"

    class Notifiers:
        PREFIX = "/api/notifiers"
        LIST = ""
        CREATE = ""
        SERVICES = "/services"
        DETAIL = "/{nid}"
        CONFIG = "/{nid}/config"
        TEST = "/{nid}/test"
        MINE = "/mine"
        MINE_ENTRY = "/mine/{eid}"

    class WebSockets:
        SOCKET = "/api/ws"

    class External:
        """Paths of the exchange APIs (no host and no scheme: the host is the exchange row's api_base)."""

        class Binance:
            TICKER = "/api/v3/ticker/bookTicker"
            DEPTH = "/api/v3/depth"

        class Bybit:
            TICKERS = "/v5/market/tickers"
            ORDERBOOK = "/v5/market/orderbook"
            WALLET_BALANCE = "/v5/account/wallet-balance?"

        class Jupiter:
            ORDER = "/swap/v2/order"
            TOKEN_SEARCH = "/tokens/v2/search"

        class Lbank:
            DEPTH = "/api/v3/market/depth"
            SYMBOLS = "/api/v3/market/symbols"
            TICKERS = "/api/v3/market/tickers"
            WALLET_BALANCE = "/api/v3/account/wallet-balance"      # no trailing '?': the same path is signed, and the signature covers the path alone

        class Mexc:
            ACCOUNT = "/api/v3/account?"                            # trailing '?' like Bybit.WALLET_BALANCE: the query is signed
            DEPTH = "/api/v3/depth"
            EXCHANGE_INFO = "/api/v3/exchangeInfo"
            TICKER = "/api/v3/ticker/bookTicker"

