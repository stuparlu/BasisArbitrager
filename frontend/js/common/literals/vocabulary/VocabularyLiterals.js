/** Words the frontend and backend share: live-socket topics and protocol operations, the `what` values of the `changed`
 *  push, the settings keys the UI reads or writes, and the websocket close codes. Read as
 *  `VocabularyLiterals.TOPICS.dashboard`, `VocabularyLiterals.SETTINGS.collectorHistoryDays`. */
export class VocabularyLiterals {
  /** Live subscriptions (`socket.subscribe(topic, …)`). */
  static TOPICS = Object.freeze({dashboard: 'dashboard', state: 'state', book: 'book', changed: 'changed'});

  /** Operations on the live socket. */
  static OPERATIONS = Object.freeze({sub: 'sub', unsub: 'unsub', ping: 'ping', pong: 'pong', ready: 'ready', error: 'error'});

  /** `msg.what` of the `changed` push: which entity group was edited. */
  static CHANGED = Object.freeze({
    settings: 'settings', users: 'users', exchanges: 'exchanges', accounts: 'accounts', pairs: 'pairs',
    markets: 'markets', tokens: 'tokens', triangular: 'triangular', watchlist: 'watchlist',
    database: 'database', refresh: 'refresh', collector: 'collector', events: 'events', notifiers: 'notifiers',
  });

  /** Settings keys the UI reads or writes (`GET /api/settings` values). */
  static SETTINGS = Object.freeze({
    collectorInterval: 'collector.interval_s',
    collectorMaxQuoteAge: 'collector.max_quote_age_s',
    collectorHistoryDays: 'collector.history_days',
    liveTicksMax: 'ui.live_ticks_max',
  });

  /** Exchange kinds and market types: what the database stores -> what the UI shows. Both are acronyms or proper names, never lower case. */
  static KIND_LABELS = Object.freeze({cex: 'CEX', dex: 'DEX'});
  static TYPE_LABELS = Object.freeze({spot: 'Spot', perp: 'Perp', dex: 'DEX'});
  /** The values the API stores and accepts for an exchange kind (the keys of KIND_LABELS): compare and send with these, never with a word typed at the call site. */
  static KIND_VALUES = Object.freeze({cex: 'cex', dex: 'dex'});
  static LABEL_VERBS = Object.freeze(['buy', 'sell']);          // a route label's verbs stay lower case

  /** Websocket close codes the client acts on. */
  static CLOSE_SESSION_ENDED = 4401;
  static CLOSE_REFUSED = 4403;
}
