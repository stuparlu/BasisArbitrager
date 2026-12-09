"""Exchange websocket feeds: the venues PUSH best bid/ask to the backend instead of the collector fetching every market over REST each cycle.

Files: BALiveStore.py (BALiveStore), BAQuoteConnection.py (BALiveStore writer, best bid/ask), BABookConnection.py (live order books),
BAFeeds.py (the supervisor), BAFeedClock.py (now_ms), BARecycle.py (planned reconnect).

Pieces:
  BALiveStore  market id -> (quote, received at). Written by the feed connections, read by the collector (history snapshots) and the dashboard (live overlay).
  BAQuoteConnection  one websocket connection to one exchange (one per exchange + market group + chunk of `feed.<exchange>.max_streams` topics): connects, subscribes,
              keeps the subscriptions equal to what the plan wants (sends subscribe/unsubscribe diffs, no reconnect), parses, pings, reconnects with
              backoff, and opens a fresh connection before the venue's maximum connection age.
  BAFeeds      the supervisor, on its own thread with its own event loop (started and stopped by the collector).
              Every few seconds (and on `resync()` after a write) it computes the plan from the database and the settings and reconciles the connections with it.

Live order books (Live market page) are separate: BABookConnection, one connection per viewed market, opened while somebody watches it (`BAFeeds.book`), closed
`feed.book_idle_s` after the last viewer, at most `feed.<exchange>.max_books` per exchange, only with `feed.enabled` and the exchange's own switch. Without a fresh
streamed book the caller fetches over REST.

A market streams only when ALL of these hold: setting feed.enabled, setting collector.enabled, the exchange is enabled and has stream_enabled, its adapter is
`streamable`, the market is on an enabled watchlist row, and it is within feed.<exchange>.max_markets. Everything else keeps using REST (the collector
decides per market and per cycle: a fresh stream value or `fetch`). Turning a switch off closes the connections without a restart.
Every limit of a venue is a setting (feed.<exchange>.*): nobody edits code when an exchange changes one."""
from .BAFeeds import BAFeeds, default_connector, feeds
