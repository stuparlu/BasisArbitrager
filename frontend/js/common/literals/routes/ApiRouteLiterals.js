/** Every path the UI talks to: the REST resources, the sub-paths, the query parameter names and the live websocket URL.
 *  `api/index.js` builds the URLs from these; no view knows a path. Read as
 *  `ApiRouteLiterals.USERS`, `ApiRouteLiterals.withId(ApiRouteLiterals.USERS, id)`. */
export class ApiRouteLiterals {
  static PREFIX = '/api/';
  static WEBSOCKET = '/api/ws';
  static SEPARATOR = '/';
  static QUERY_START = '?';
  static QUERY_SEPARATOR = '&';
  static QUERY_ASSIGN = '=';

  // resources
  static AUTH_LOGIN = 'auth/login';
  static AUTH_LOGOUT = 'auth/logout';
  static AUTH_ME = 'auth/me';
  static AUTH_PASSWORD = 'auth/password';
  static STATE = 'state';
  static EVENTS = 'events';
  static EVENTS_SEEN = 'events/seen';
  static COLLECTOR = 'collector';
  static SETTINGS = 'settings';
  static REFRESH = 'refresh';
  static DASHBOARD = 'dashboard';
  static HISTORY = 'history';
  static INFO = 'info';
  static DATABASE = 'database';
  static DATABASE_CLEANUP = 'database/cleanup';
  static DATABASE_BACKUP = 'database/backup';
  static DATABASE_LOAD = 'database/load';
  static REPORTS = 'reports';
  static USERS = 'users';
  static NOTIFIERS = 'notifiers';
  static NOTIFIERS_SERVICES = 'notifiers/services';
  static NOTIFIERS_MINE = 'notifiers/mine';
  static EXCHANGES = 'exchanges';
  static TOKENS = 'tokens';
  static ACCOUNTS = 'accounts';
  static PAIRS = 'pairs';
  static MARKETS = 'markets';
  static TRIANGULAR = 'triangular';
  static TRIANGULAR_EXCHANGES = 'triangular/exchanges';
  static WATCHLIST = 'watchlist';

  // sub-paths
  static PASSWORD = 'password';
  static CREDENTIALS = 'credentials';
  static TEST = 'test';
  static NOTIFIERS_CONFIG = 'config';
  static MARKETS_SUFFIX = 'markets';
  static BOOK = 'book';

  // query parameter names
  static Q_USER_ID = 'user_id';
  static Q_WATCH_ID = 'watch_id';
  static Q_UNREAD_ONLY = 'unread_only';
  static Q_MINUTES = 'minutes';
  static Q_DEPTH = 'depth';
  static Q_FROM_TS = 'from_ts';
  static Q_TO_TS = 'to_ts';

  static withId(base, id) { return base + ApiRouteLiterals.SEPARATOR + id; }
  static withAction(base, id, action) { return ApiRouteLiterals.withId(base, id) + ApiRouteLiterals.SEPARATOR + action; }
  static link(...parts) { return parts.join(ApiRouteLiterals.SEPARATOR); }
  /** `withQuery('history', {watch_id: 5, minutes: 60})` -> 'history?watch_id=5&minutes=60'; an empty set adds no '?'. */
  static withQuery(path, params) {
    const pairs = Object.entries(params).map(([name, value]) => name + ApiRouteLiterals.QUERY_ASSIGN + value);
    return pairs.length ? path + ApiRouteLiterals.QUERY_START + pairs.join(ApiRouteLiterals.QUERY_SEPARATOR) : path;
  }
}
