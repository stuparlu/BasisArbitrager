/** Every page id, view id, in-app route and old URL — one table, so adding a page or a view is one line here.
 *  Read as `RouteLiterals.PAGES.arbitrage`, `RouteLiterals.VIEWS.admin.general`,
 *  `RouteLiterals.href(RouteLiterals.PAGES.arbitrage, RouteLiterals.VIEWS.arbitrage.live)`. */
export class RouteLiterals {
  static HASH = '#';
  static SEPARATOR = '/';
  static HASH_PATTERN = /^#\/?/;

  static PAGES = Object.freeze({arbitrage: 'arbitrage', reports: 'reports', admin: 'admin'});

  static VIEWS = Object.freeze({
    arbitrage: Object.freeze({
      dashboard: 'dashboard', opportunities: 'opportunities', events: 'events', triangular: 'triangular',
      history: 'history', pairs: 'pairs', live: 'live',
    }),
    admin: Object.freeze({
      general: 'general', users: 'users', exchanges: 'exchanges', tokens: 'tokens',
      accounts: 'accounts', notifiers: 'notifiers', settings: 'settings', account: 'login',
    }),
  });

  /** Subtabs inside one view (not routable on their own; the hash of the parent view carries them). */
  static SUBTABS = Object.freeze({crossExchange: 'cross-exchange', triangular: 'triangular'});

  /** The view a page opens when the URL names none. */
  static DEFAULT_VIEW = Object.freeze({arbitrage: 'dashboard', admin: 'general'});

  /** The tab a normal (non-admin) user lands on inside Account. */
  static USER_HOME = 'accounts';

  /** What a normal user may open under Account. */
  static USER_VIEWS = Object.freeze(['accounts', 'login']);

  /** Old view names that still resolve inside the Arbitrage page. */
  static ARBITRAGE_ALIASES = Object.freeze({watchlist: 'opportunities', triangular: 'opportunities'});

  /** Old top-level URLs and where they live now. */
  static LEGACY = Object.freeze({
    dashboard: ['arbitrage', 'dashboard'],
    watchlist: ['arbitrage', 'opportunities'],
    history: ['arbitrage', 'history'],
    pairs: ['arbitrage', 'pairs'],
    live: ['arbitrage', 'live'],
    triangular: ['arbitrage', 'triangular'],
    exchanges: ['admin', 'exchanges'],
    users: ['admin', 'users'],
    credentials: ['admin', 'accounts'],
  });

  /** Views that moved from Arbitrage to Admin (the old `#arbitrage/<view>` URLs redirect). */
  static MOVED_TO_ADMIN = Object.freeze(['users', 'exchanges', 'accounts']);

  static href(...parts) { return RouteLiterals.HASH + parts.join(RouteLiterals.SEPARATOR); }
}
